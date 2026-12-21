"""Register a fixed set of trials before playing. No retry or substitution of a failed run."""
from __future__ import annotations
import argparse,hashlib,json,secrets,subprocess,sys,time,math,shutil,os
from pathlib import Path
from run import ROOT,WORK,src_hash,dump,read,time_str,valid_name
from pilot.audit import scan,sha
from pilot.client import running,profile_hashes
from pilot.wallet import read_wallet,settle
from pilot.config import RunConfig,mode
from pilot.options import choose_tech,talents
from pilot.talent_matrix import assignments,validate_modes

def wilson(k,n):
    if not n:return [0,1]
    z=1.95996398454
    p=k/n;a=1+z*z/n;b=p+z*z/(2*n);d=z*math.sqrt((p*(1-p)+z*z/(4*n))/n)
    return [(b-d)/a,(b+d)/a]

def excluded_seeds():
    excluded=set()
    for path in (WORK/'runs').glob('*/plan.json'):
        excluded.add(read(path)['request']['seed'])
    for path in (WORK/'practice').glob('*/practice.json'):
        excluded.add(read(path)['request']['seed'])
    for path in (WORK/'series').glob('*/registration.json'):
        excluded.update(r['seed'] for r in read(path)['rows'])
    for path in (WORK/'devsets').glob('*/plan.json'):
        excluded.update(read(path).get('seeds',[]))
    for path in (ROOT/'models').glob('*fit.json'):
        doc=read(path)
        for k in ('train_seeds','test_seeds','holdout_seeds','distinct_seeds','seeds'):
            rows=doc.get(k)
            if isinstance(rows,list):excluded.update(row for row in rows if type(row)==int)
        for q in doc.get('split') or ():
            if isinstance(q,dict) and type(q.get('seed'))==int:excluded.add(q['seed'])
    return excluded

def new_seeds(n):
    excluded=excluded_seeds()
    vals=[]
    while len(vals)<n:
        seed=secrets.randbelow(2050000000)+1
        if seed not in excluded:
            vals.append(seed);excluded.add(seed)
    return vals


def register(series,kind,rows,profile,design="fixed"):
    series=valid_name(series);valid_name(profile)
    if kind=='evaluation':
        if not rows:raise ValueError('未登记对局')
        dm,_=mode(rows[0]['mode'])
        validate_modes(rows,dm,design)
        for row in rows:
            talents(row['traits'],row['style'])
            choose_tech(row['tech'],dm,row['style'])
    archive=WORK/'series'/series
    archive.mkdir(exist_ok=False,parents=True)
    pin=src_hash()
    for rel,expected in pin['files'].items():
        dest=archive/'controller'/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/rel,dest)
        if sha(dest)!=expected:raise ValueError('changed during freeze')
    cfg=dict(name=series,registered=time_str(),kind=kind,profile=profile,policy=pin['policy'],files=pin['files'],rows=rows)
    if kind=='evaluation':
        if len(set(r['seed'] for r in rows))!=len(rows):raise ValueError('evaluation seeds must be unique')
        cfg['trait_design']=design
        cfg['threshold']=math.ceil(.8*len(rows))
    dump(archive/'profile-at-registration.json',read_wallet(profile))
    cfg['profile_digest']=sha(archive/'profile-at-registration.json')
    dump(archive/'registration.json',cfg)
    (archive/'registration.sha256').write_text(sha(archive/'registration.json'),encoding='ascii')
    return archive

def score(archive):
    plan=read(archive/'registration.json')
    if sha(archive/'registration.json')!=(archive/'registration.sha256').read_text(encoding='ascii').strip():raise ValueError('registration changed')
    if plan['kind']=='evaluation':
        validate_modes(plan['rows'],mode(plan['rows'][0]['mode'])[0],plan.get('trait_design','fixed'))
    stats=[];done=0;wins=0;credits=0
    path=archive/'opening-profile.json'
    expected_wallet=read(path) if path.is_file() else None
    if 'profile_digest' in plan:
        original=archive/'profile-at-registration.json'
        if sha(original)!=plan['profile_digest'] or expected_wallet is not None and expected_wallet!=read(original):raise ValueError('opening profile is not the registered profile')
    for row in plan['rows']:
        folder=WORK/'runs'/row['id']
        sig=folder/'audit.json';v=read(sig) if sig.exists() else {}
        result=folder/'result.json'
        if not result.exists():
            bad=archive/(row['id']+'.failed')
            if bad.exists():done+=1
            stats.append(dict(name=row['id'],status='error' if bad.exists() else 'pending',cleared=False))
            continue
        info=read(result)
        bound=info['policy']==plan['policy'] and info['request']['seed']==row['seed'] and info['kind']==plan['kind'] and info['profile']==plan['profile'] and info['style']==row['style'] and info['risk']==row['risk'] and info['motion']==row['motion'] and info.get('avoid','forecast')==row['avoid'] and info['unlocks']==row['unlocks']
        if plan['kind']=='evaluation' and info.get('status')!='error':
            dm,_=mode(row['mode'])
            request=RunConfig(difficulty=row['mode'],traits=talents(row['traits'],row['style']),chapter=1,start='castle',skip_story=False,fps=0).payload(row['seed'])
            request['techMask']=choose_tech(row['tech'],dm,row['style'])
            bound=bound and request==info['request'] and not info['practice'] and not info['window'] and info['budget']==row['limit'] and info.get('ending','mirror')==row.get('ending','mirror')
            bound=bound and expected_wallet is not None and expected_wallet==read(folder/'start.json') and info['files']==plan['files']
            if (folder/'end.json').is_file():
                updated=read(folder/'end.json')
                if 'profile_digest' in plan:
                    bound=bound and v.get('valid') and updated==settle(expected_wallet,read(folder/'latest.json'),v)
                expected_wallet=updated
            elif info['status'] not in ('user_stop','error'):
                bound=False
            if v.get('valid') and 'profile_digest' in plan:
                bound=bool(bound and info['name']==row['id']==v.get('name') and info.get('audited')
                           and info['policy']==v.get('policy') and info.get('history_policy','first')=='first'
                           and info['status']==v['outcome'] and info['inputs']==v['frames'] and not info.get('exclude'))
        last=info.get('last',{})
        win=bound and v.get('cleared') is True and info.get('cleared') is True
        if win:wins+=1
        if bound and v.get('mirror_credit'):credits+=1
        done+=1
        stats.append(dict(name=row['id'],status=info['status'],cleared=win,mirror_credit=bool(bound and v.get('mirror_credit')),bound=bound,verified=v.get('valid',False),chapter=last.get('chapter',''),room=last.get('room',0),hp=last.get('hp',0),kills=last.get('kills',0),boss=last.get('bossKills',0),revives=last.get('revives',0),seconds=info['seconds'],ending=last.get('resultSource'),trace=info.get('trace')))
    n=len(plan['rows']);complete=done==n
    summary=dict(name=plan['name'],kind=plan['kind'],started=plan['registered'],updated=time_str(),policy=plan['policy'],requested=n,finished=done,complete=complete,wins=wins,mirror_credits=credits,rows=stats,
                 fraction=wins/n if complete else None,interval=wilson(wins,n) if complete else None,accepted=bool(complete and plan['kind']=='evaluation' and n>=10 and wins>=plan['threshold'] and all(s.get('bound') and s.get('verified') for s in stats)))
    dump(archive/'score.json',summary)
    return summary

def play(archive):
    plan=read(archive/'registration.json');base=profile_hashes()
    wallet=WORK/'profiles'/(plan['profile']+'.json')
    if not (archive/'opening-profile.json').exists() and not (WORK/'runs'/plan['rows'][0]['id']).exists():
        first=read_wallet(plan['profile'])
        if 'profile_digest' in plan and first!=read(archive/'profile-at-registration.json'):raise RuntimeError('profile changed before launch')
        dump(archive/'opening-profile.json',first)
    for k,row in enumerate(plan['rows']):
        if sha(archive/'registration.json')!=(archive/'registration.sha256').read_text(encoding='ascii').strip():raise RuntimeError('plan drift')
        name=valid_name(row['id']);folder=WORK/'runs'/name
        if (folder/'result.json').exists() or (archive/(name+'.failed')).exists():continue
        if folder.exists():raise RuntimeError('cannot resume partial trial')
        if (WORK/'STOP').exists() or (archive/'STOP').exists():break
        if running() or profile_hashes()!=base:raise RuntimeError('external Skul or save change')
        controller=archive/'controller'
        for rel,h in plan['files'].items():
            if not (controller/rel).resolve().is_relative_to(controller.resolve()) or sha(controller/rel)!=h:
                raise RuntimeError('policy drift')
        print(time_str(),k+1,len(plan['rows']),name,row['mode'],row['seed'],row['style'],flush=True)
        command=[sys.executable,'-B','-u',str(controller/'run.py'),'--kind',plan['kind'],'--name',name,'--profile',plan['profile']]
        if plan['kind']=='evaluation':command.extend(['--start','castle'])
        for key in ('mode','style','seed','traits','risk','motion','avoid','limit','unlocks','tech'):
            command.extend(('--'+key,str(row[key])))
        with (WORK/(name+'.log')).open('xb') as stream,(WORK/(name+'.err')).open('xb') as err:
            c=subprocess.run(command,cwd=controller,env=dict(os.environ,PYTHONUTF8='1'),stdout=stream,stderr=err,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if c.returncode and not (folder/'result.json').exists():(archive/(name+'.failed')).write_text(str(c.returncode),encoding='ascii')
        report=score(archive)
        print(json.dumps(report['rows'][k],ensure_ascii=False),flush=True)
        if running() or profile_hashes()!=base:raise RuntimeError('isolation check failed')
        if c.returncode or report['rows'][k]['status']=='user_stop':break
        if not report['rows'][k].get('verified') or not report['rows'][k].get('bound'):break
    report=score(archive)
    print('closed',report['finished'],'of',report['requested'],'wins',report['wins'],flush=True)
    return report
def main():
    pa=argparse.ArgumentParser()
    pa.add_argument('series',type=valid_name)
    pa.add_argument('--resume',action='store_true')
    pa.add_argument('--summary',action='store_true')
    pa.add_argument('--kind',choices=('evaluation','dev'),default='evaluation')
    pa.add_argument('--profile',type=valid_name,default='selected')
    pa.add_argument('--count',type=int,default=10)
    pa.add_argument('--mode',default='dm10')
    pa.add_argument('--style',default='auto')
    pa.add_argument('--risk',choices=('on','off','shadow'),default='on')
    pa.add_argument('--avoid',choices=('reactive','forecast'),default='forecast')
    pa.add_argument('--motion',choices=('graph','search'),default='search')
    pa.add_argument('--traits',default='max',help='max / none / 12 项 JSON 数组 / varied-v1（预登记的十个合法加点）')
    pa.add_argument('--tech',default='auto')
    pa.add_argument('--unlocks',choices=('hold','curated'),default='curated')
    pa.add_argument('--limit',type=int,default=1050000)
    pa.add_argument('--design',type=Path,help='Development rows only')
    a=pa.parse_args();root=WORK/'series'/a.series
    if a.summary:print(json.dumps(score(root),indent=1,ensure_ascii=False));return
    if not a.resume:
        if a.design and a.kind!='dev':raise ValueError('A custom design is for development only')
        if not 1<=a.count<=99:raise ValueError('invalid trial count')
        cases=read(a.design) if a.design else [dict(seed=x) for x in new_seeds(a.count)]
        varying=a.traits=='varied-v1'
        if varying and (len(cases)!=10 or a.design):raise ValueError('变动天赋使用预设十局，不能替换顺序或自设试次')
        levels=assignments(mode(a.mode)[0]) if varying else [a.traits]*len(cases)
        rows=[]
        for i,case in enumerate(cases):
            r=dict(mode=a.mode,style=a.style,risk=a.risk,motion=a.motion,avoid=a.avoid,traits=levels[i],tech=a.tech,unlocks=a.unlocks,limit=a.limit)
            r.update(case);r['id']=a.series+'-%02d'%(i+1)
            rows.append(r)
        register(a.series,a.kind,rows,a.profile,'varied-v1' if varying else 'fixed')
    play(root)
if __name__=='__main__':main()
