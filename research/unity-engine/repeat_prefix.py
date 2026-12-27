"""Preserve every draw of a repeated unaltered prefix, even when no two trajectories agree."""
from engine_run import *
from engine_bench import knobs
from actor_review import load_actor
from engine_only_review import projection,inspect_one
from action_availability import decode,confirm
from reserve_probe import identity
from evidence import GROUPS
import numpy as np
from itertools import combinations
from collections import Counter,defaultdict

APPS={'A':'pureclock26','B':'canact27b'}
def order():
    rows=[]
    for n in range(6):
        forms='AB'if n%2==0 else'BA'
        rows.extend(('late',x)for x in forms)
        if n in (1,4):rows.extend(('tree',x)for x in forms)
    return rows
def origin():
    target,commands=identity();e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    bad=e/'核验/reserve_base27_reserve.json';s=read(bad)
    must(s['identity']==target and not s['admissible']and not s['effects']and
        s['baseline']is None and target['case']=='late','earlier refusal')
    selected=target['rules'][0];count=selected['end'];limit=selected['earlier']
    docs={}
    for role,phase in [('tree','risk_clock27'),('late','risk_transfer27')]:
        path=e/'核验'/(phase+'_timing.json');report=read(path);study=read(e/'work'/(phase+'.json'))
        pick,=[r for r in report['samples']if r['case']==role]
        key,=[r['label']for r in study['allocation']if r['case']==role];folder=e/'实验'/key/'slot01'
        proof=e/'work'/(phase+'-receipts')/(key+'.verified.json')
        must(report['accepted']and pick['observed']>count and pick['receipt']==sha(proof)and
           all(sha(folder/k)==v for k,v in read(proof)['measurement'].items())and
           read(folder.parent/'manifest.json')['case']==read(e/'基准/design02.json')['cases'][role],'source')
        payload=(folder/'actions.bin').read_bytes()[:4*count]
        docs[role]=dict(tag=key,reference=sha(path),authority=sha(proof),source=sha(folder/'actions.bin'),
                  prefix=hashlib.sha256(payload).hexdigest())
    must(docs['late']['tag']==target['source']and docs['late']['prefix']==sha(e/'实验/reserve_base27_inputs/0_original.bin'),'no intervention')
    app={k:sha(d/'builds'/k/'bin/SkulGym.dll')for k in APPS.values()}
    for k,v in app.items():
        meta=read(d/'builds'/k/'engine-only.json')
        must(meta['program']==v and meta['game']==sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll'),'builds')
    must(read(d/'builds/canact27b/engine-only.json')['extension']==confirm(),'observer')
    return dict(reference=docs,code={k:sha(here/k)for k in ('repeat_prefix.py','engine_run.py','suite.py','evidence.py',
        'engine_bench.py','engine_only_review.py','actor_review.py','reserve_probe.py','action_availability.py','capacity.py','resources.py')},
        size=count,cut=limit,apps=app,failed=sha(bad),question=sha(next((e.parent/'小骨实战/原版加速与自主玩家26').glob('40-*.md'))))
def planned(tag,certificate):
    out=[];groups={}
    for i,(case,arm)in enumerate(order()):
        build=APPS[arm];options=knobs(build,{})
        if arm=='B':options['LAB_ACTION_AUDIT']='1'
        label=slug(f'{tag}_{i:02d}')
        groups[label]=dict(arm=arm,case=case)
        out.append([label,'--case',case,'--mode','engine','--threads','1','--build',build,
                  '--batch','960','--frames',str(certificate['size']),'--extra',json.dumps(options,separators=(',',':')),
                  '--tape','@runs/'+tag+'_inputs/'+case+'.bin'])
    return out,groups
def register(tag,until):
    e=envroot('SKUL_EVIDENCE');bundle=origin();jobs,groups=planned(slug(tag),bundle)
    must(time.time()<until<=time.time()+86400,'deadline')
    area=e/'实验'/(tag+'_inputs');area.mkdir()
    for c,r in bundle['reference'].items():
        path=area/(c+'.bin')
        with path.open('xb')as f:f.write((e/'实验'/r['tag']/'slot01/actions.bin').read_bytes()[:4*bundle['size']])
        must(sha(path)==r['prefix'],'immutable')
    save(e/'work'/(tag+'.json'),dict(issued=stamp(),until=until,design=sha(e/'基准/design02.json'),versions=bundle['apps'],
        driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),
        evidence=bundle,jobs=jobs,allocation=groups))
    print('REGISTERED',len(jobs),bundle['size'],bundle['cut'])
def confirm_jobs(tag):
    e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(tag)+'.json');q=read(f);c=origin()
    must(q['evidence']==c and q['versions']==c['apps']and (q['jobs'],q['allocation'])==planned(tag,c)
         and q['design']==sha(e/'基准/design02.json')and
         all(sha(e/'实验'/(tag+'_inputs')/(name+'.bin'))==v['prefix']for name,v in c['reference'].items()),'registration')
    return e,f,q,c
def series(t):
    axes={}
    for name,fields in GROUPS.items():
        if name=='physics':axes[name]=(t('fixedNext')-t('fixed')).reshape(-1,1)
        else:axes[name]=np.stack([t(k)for k in fields],axis=1)
    axes['keys']=np.stack([t(k)for k in ('mask','held','sampled','pressed','released')]+[
        t(k)-t('unity')[0]for k in ('unity','unityNext','bind')],axis=1)
    return axes
def signature(axes,n):
    h=hashlib.sha256()
    for k in sorted(axes):
        z=axes[k][:n].copy();z[z==0]=0
        must(np.isfinite(z).all(),'finite states')
        h.update(k.encode('ascii'));h.update(z.astype('<f8',copy=False).tobytes())
    return h.hexdigest()
def difference(a,b):
    result={}
    for key in a:
        must(a[key].shape==b[key].shape,'time range')
        diff=np.flatnonzero(np.any(a[key]!=b[key],axis=1))
        if diff.size:result[key]=dict(first=int(diff[0]),n=int(len(diff)))
    return result
def marker(m):
    return min((q['first']for q in m.values()),default=None)
def observed(t,actor):
    p={};q={};n=t.num
    for k,m in [('fixedDt','fixedDt'),('step_dt','delta'),('scale','speed'),('globalDt','globalDt'),('requested','mask'),
                ('held','held'),('pressed','pressed'),('released','released')]:
        p[k]=t(m)[:,None];q[k]=actor[k][:n,None]
    for k,m in [('maxHp','hpmax'),('kills','kills'),('gold','gold'),('bones','bone'),('room','roomNext'),
                ('hp','hp'),('x','px'),('y','py'),('taken','taken'),('damage','damage')]:
        p[k]=t(m)[:,None];q[k]=actor[k][1:n+1,None]
    p['physics']=(t('fixedNext')-t('fixed'))[:,None];q['physics']=(actor['fixedAfter'][:n]-actor['fixed'][:n])[:,None]
    return difference(p,q)
def summary(rows,pairs,limit):
    counts={}
    for case in ('tree','late'):
        g={}
        for arm in 'AB':
            s=[v for v in rows if v['case']==case and v['arm']==arm]
            g[arm]=dict(starts=len(s),prefix=sorted(Counter(v['prefix']for v in s).values(),reverse=True),
                distinct=len({v['complete']for v in s}),before=sum(v['first_original']is not None and v['first_original']<limit for v in s))
        g['pairs']={}
        for level in ('AA','BB','AB'):
            z=[v for v in pairs if v['case']==case and v['arms']==level]
            hits=[v['first']for v in z if v['first']is not None and v['first']<limit]
            g['pairs'][level]=dict(pairs=len(z),matched=sum(v['equivalent']for v in z),before=len(hits),
                range=[min(hits),max(hits)]if hits else [],different_keys=sum('keys'in v['changes']for v in z))
        counts[case]=g
    return counts
def analyze(tag):
    e,f,q,v=confirm_jobs(tag);book=e/'work'/(tag+'-receipts')
    must(sha(f)==read(book/'protocol.json')['protocol'],'batch')
    actors={c:load_actor(e/'实验'/w['tag']/'slot01')[0]for c,w in v['reference'].items()}
    rows=[];pairs=[];trials=defaultdict(list)
    for job in q['jobs']:
        k=job[0];arm=q['allocation'][k]['arm'];c=q['allocation'][k]['case'];b=APPS[arm]
        folder=e/'实验'/k;ticket=book/(k+'.json');r=read(ticket);cfg=read(folder/'manifest.json')
        tape=e/'实验'/(tag+'_inputs')/(c+'.bin')
        must(r['exit']==0 and len(r['hashes'])==4 and all(sha(folder/a)==g for a,g in r['hashes'].items())and
           cfg['case']==read(e/'基准/design02.json')['cases'][c]and cfg['options']['tape']['sha']==sha(tape)and
           cfg['options']['extra']==json.loads(job[job.index('--extra')+1]),'launch proof')
        score,views=inspect_one(folder,tape,v['apps'][b],1,v['size']);t,=views
        must(score['finished']and not score['alarms']and not score['page_growth']and score['callbacks']==t.num==v['size'],'health')
        path=t.slot/'dash-window.bin'
        if arm=='B':decode(t)
        must(path.exists()==(arm=='B'),'sensor role')
        a=series(t);orig=observed(t,actors[c]);first=marker(orig)
        row=dict(case=c,arm=arm,label=k,receipt=sha(ticket),metrics=score,probe=sha(path)if path.exists()else None,
             first_original=first,original=orig,prefix=signature(a,v['cut']),complete=signature(a,v['size']))
        rows.append(row);trials[c].append((row,t,a))
    for c,group in trials.items():
        for (r,a,u),(s,b,w)in combinations(group,2):
            changes=difference(u,w);first=marker(changes);stats=projection(a,b)
            must((r['prefix']==s['prefix'])==(first is None or first>=v['cut'])and
                 (r['complete']==s['complete'])==(not changes)and (not stats['equivalent']or not changes),'match')
            pairs.append(dict(case=c,labels=[r['label'],s['label']],arms=''.join(sorted([r['arm'],s['arm']])),
                first=first,changes=changes,extra=stats['other'],end=stats['end'],equivalent=stats['equivalent']))
    results=summary(rows,pairs,v['cut'])
    dest=e/'核验'/(tag+'_agreement.json')
    data=dict(reference=sha(f),evidence=v,rows=rows,pairs=pairs,summary=results,
       scope='Every repeat retained. Runs may be shared by pairs. No treatment applied, no online outcome or independent estimate of win rate.')
    if dest.exists():must(read(dest)==data,'reproduction')
    else:save(dest,data)
    print(results)
if __name__=='__main__':
    if sys.argv[1]=='plan':register(sys.argv[2],float(sys.argv[3]))
    else:analyze(sys.argv[1])
