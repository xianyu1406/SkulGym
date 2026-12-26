"""Post hoc time-to-progress report on existing autonomous runs with nominally identical starts.
A target that is not reached is never filled. Chapter time is interval-censored at explicit responses.
"""
from engine_run import *
from statistics import median
from collections import defaultdict,Counter

def cost(rooms,batches,k):
    stamps={0:0.};last=0;clock=0.
    for idx,steps,t,*_ in batches:
        must(idx==last+steps and t>=clock,'nonmonotone response')
        stamps[idx]=t;last=idx;clock=t
    before=(0,0.)
    for i,room,chapter,instance in rooms:
        must(i in stamps and 0<=i<=last,'unknown frame')
        if chapter=='Chapter'+str(k):
            return dict(after_tick=before[0],after_seconds=before[1],by_tick=i,by_seconds=stamps[i],room=room)
        if chapter in ['Chapter'+str(n)for n in range(1,k)]:before=i,stamps[i]
    return None
def one(e,key,slot,expected,program):
    h=e/'实验'/slug(key);meta=read(h/'manifest.json');o=meta['options']
    must(o['mode']=='auto'and meta['case']==expected and o['repeats']==1 and o['batch']==960,'entry')
    lane=h/('slot%02d'%slot)
    security=read(h/'safety.json');must(security['no_clients']and security['original_binaries_unchanged']and security['save_unchanged']and
        not security['faults']and read(lane/'admission.json')['dll']==program,'protection')
    root=lane/'e000';r=read(root/'result.json');b=read(root/'batches.json');last=read(root/'latest.json')
    must(r['frames']==last['frame']==b[-1][0]and last['difficulty']==-1 and last['traits']==expected['request']['traits'],'complete measurement')
    actual={str(k):cost(r['rooms'],b,k)for k in range(2,6)}
    return dict(key=key,slot=slot,threads=o['threads'],start=sha(lane/'start.json'),result=sha(root/'result.json'),batches=sha(root/'batches.json'),
         setup=r['startup']+r['reset'],seconds=r['wall'],n=r['frames'],terminal=r['terminal'],end_chapter=last['chapter'],milestones=actual)
def aggregate(rows):
    info={}
    for j in range(2,6):
        key=str(j);h=[(x['milestones'][key],x['setup'])for x in rows if x['milestones'][key]is not None]
        bounds=None
        if len(h)==len(rows):
            bounds=dict(active=[median(q[s+'_seconds']for q,w in h)for s in ('after','by')],
                controls=[median(q[s+'_tick']for q,w in h)for s in ('after','by')],
                with_setup=[median(q[s+'_seconds']+w for q,w in h)for s in ('after','by')])
        info[key]=dict(observed=len(h),all=len(rows),median_if_all=bounds)
    return info
def review(ordinary,comparison,out):
    e=envroot('SKUL_EVIDENCE')
    v=e/'核验'/slug(ordinary)/'rotations.json';x=e/'核验'/(slug(comparison)+'.json')
    a=read(v);b=read(x);origin=read(e/'基准/design02.json')['cases']['castle']
    d=envroot('SKUL_LAB');dll=sha(d/'builds/polling03/bin/SkulGym.dll')
    original=read(e/'基准/controller.json')['files']['bin/SkulGym.dll']
    groups=defaultdict(list)
    for case in a['series']:
        for i in range(case['clients']):
            row=one(e,case['label'],i+1,origin,dll);row['warnings']=case['label']in a['total']['unqualified']
            groups['first_candidate_'+str(case['clients'])].append(row)
    for key,p in b['observed'].items():
        q=one(e,key,1,origin,original);q['warnings']=bool(p['pressure']or any(p['status'].values()))
        groups['original_'+str(q['threads'])].append(q)
    must(len({r['start']for runs in groups.values()for r in runs})==1,'different wallet source')
    report={k:aggregate(runs)for k,runs in groups.items()}
    for name,table in report.items():print(name,table['3'],table['4']['observed'])
    save(e/'核验'/(slug(out)+'.json'),dict(profile=origin['type'],code=sha(Path(__file__)),sources=[sha(v),sha(x)],rows=groups,results=report,
       scope='Earlier accelerated profile, not the later journal or appraisal variant. Original controls had a longer cap. Explicit earliest chapter observations only. All trajectories are dependent within one ordinary starting scenario. Post hoc, no completion claim.'))
if __name__=='__main__':review(*sys.argv[1:4])
