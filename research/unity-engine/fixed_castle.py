"""Whole-route input replay with no actor. Keep failures and censor non-equivalent suffixes."""
from engine_bench import *
from evidence import Trace
from service_review import distribution
from event_receipts import classify
from session_health import lane as health
from whole_game import number
import numpy as np
import csv

def setup(key,until,donors=('late_control25_1',),limit=38400):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    build='drawless26';path=d/'builds'/build
    must(time.time()<until<=time.time()+86400 and 7200<=limit<=250000 and
      len(set(donors))==len(donors)and set(donors)<={'late_control25_1','late_control25_2'},'controller scope')
    baseline=read(e/'基准/design02.json');meta=read(path/'engine-only.json');sig=sha(path/'bin/SkulGym.dll')
    must(meta['program']==sig and meta['extension']['metadata']==sha(e/'核验/geometry_calls26.json'),'version')
    trials=[];blocks=[];conditions={}
    for idx,src in enumerate(donors):
        root=e/'实验'/src;h=root/'slot01';t=Trace(h);f=t.recording/'actions.bin'
        must(t.spec['case']==baseline['cases']['castle']and t.end['terminal']=='victory'and
            classify(read(t.folder/'entry.json'),t.latest)=='observed ending'and f.stat().st_size==4*t.num and
            t.spec['options']['build']=='financial14'and t.facts()['tape']==sha(f),'pre-existing donor')
        n=min(t.num,limit)
        blocks.append(dict(case='castle',sha=sha(f),source=src,steps=n,donor=t.num,meter=sha(h/'meter-000.f64')))
        for mode in (['original','geometry','geometry','original']if not idx else['geometry','original','original','geometry']):
            k=slug('%s_%02d'%(key,len(trials)));conditions[k]=mode
            must(not(e/'实验'/k).exists(),'existing result')
            options=knobs(build,{'LAB_PRESENT_PATH':mode,'LAB_LOOP':'1'})
            trials.append([k,'--mode','engine','--case','castle','--build',build,'--threads','1','--frames',str(n),'--batch','960',
                '--timeout','1800','--extra',json.dumps(options,separators=(',',':')),'--tape','@runs/'+src+'/slot01/sample-000/actions.bin'])
    save(e/'work'/(slug(key)+'.json'),dict(issued=stamp(),until=until,design=sha(e/'基准/design02.json'),
         driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),
         versions={build:sig},blocks=blocks,jobs=trials,condition=conditions,method=sha(Path(__file__)),
         purpose='Cross-map original-engine replay, no inference. Completed inputs without physical progress do not establish speed. Report actual stage, first difference and evidence of stalls. Do not extrapolate the short profile reserve to these bounds.'))
    print('REGISTERED',len(trials),'max',sum(v['steps']*4 for v in blocks))

def interval_proof(t):
    n=t.num
    # Fixed controller tapes can leave a new trajectory standing in place.
    # Flag long intervals without progress but never change inputs or stop the game.
    mobile=np.r_[False,(np.abs(np.diff(t('px')))+np.abs(np.diff(t('py'))))>1.e-4]
    changed=mobile.copy()
    for k in ('roomNext','hp','hpmax','kills','damage','taken','bosses','gold','bone'):
        changed[1:]|=np.diff(t(k))!=0
    moments=np.r_[0,np.flatnonzero(changed),n]
    gaps=np.diff(moments);idle=gaps>=600
    flags=t('speed')==0
    return dict(no_change_max=int(gaps.max()),no_change_600=int(gaps[idle].sum()),
        moving=int(mobile.sum()),paused=int(flags.sum()),map_ready=int((t('hasMap')>0).sum()),distinct_rooms=len(np.unique(t('roomNext'))),
        terminal={k:t.latest.get(k)for k in ('chapter','room','kills','bossKills','damage','taken','hp','gold','bones','outcome','resultSource')})
def review(key,out):
    from null_draw_review import inspect
    p=envroot('SKUL_EVIDENCE')/'work'/(slug(key)+'.json');e=p.parent.parent
    s=read(p);must(s['method']==sha(Path(__file__))and s['design']==sha(e/'基准/design02.json'),'identity')
    summary=[];blocks=[]
    for j,base in enumerate(s['blocks']):
        donor=e/'实验'/base['source']/'slot01';ref=Trace(donor);tape0=ref.recording/'actions.bin'
        must(base['sha']==sha(tape0)and base['meter']==sha(donor/'meter-000.f64'),'original')
        traces=[]
        for args in s['jobs'][4*j:4*j+4]:
            k=args[0];h=e/'实验'/k;f=p.parent/(key+'-receipts')/(k+'.json');ticket=read(f)
            must(not ticket['exit']and len(ticket['hashes'])==4 and all(sha(h/a)==b for a,b in ticket['hashes'].items()),'receipt')
            cfg=read(h/'manifest.json');u=cfg['options']
            must(cfg['case']==ref.spec['case']and u['extra']==json.loads(args[args.index('--extra')+1])and
              u['frames']==base['steps']and u['tape']['sha']==base['sha']and u['threads']==1 and u['mode']=='engine','profile')
            stats,raw=inspect_one(h,tape0,s['versions']['drawless26'],1,base['steps'])
            t=raw[0];sig=projection(ref,t);reached=interval_proof(t)
            evidence=inspect(h/'slot01',s['condition'][k])
            tr=dict(name=k,receipt=sha(f),measure=stats,baseline=sig,progress=reached,screen=evidence)
            summary.append(tr);traces.append(t)
            print(k,t.num,t.end['terminal'],sig['first'],reached['distinct_rooms'],reached['no_change_max'],t.latest['chapter'],t.latest['kills'],round(stats['rate'],1),round(stats['peak'],1))
        pairs=[dict(a=a,b=b,**projection(traces[a],traces[b]))for a,b in combinations(range(4),2)]
        blocks.append(dict(source=base['source'],comparisons=pairs,all_observed=all(t.num==base['steps']for t in traces),
           consistent=all(r['equivalent']for r in pairs),common=min(q['first']if q['first']is not None else q['common']for q in pairs)))
    save(e/'核验'/(slug(out)+'.json'),dict(protocol=sha(p),rows=summary,groups=blocks,analysis=sha(Path(__file__)),
         limitations='Do not rank divergent runs by time or equate unchanged projections to a true stall. Projected no-change uses a 600-update diagnostic threshold only.'))
if __name__=='__main__':review(*sys.argv[1:3])
