"""Do not hide the reset-to-mode hand-off. Report the complete tape and startup separately."""
from timelines import *
from transition_review import intervals
from itertools import combinations
def monitor(t):
    q=context(t)
    fixed=t('fixedNext')-t('fixed')
    ms=t('unscaled')*1000
    starts=[dict(tick=k,delta_ms=float(t('delta')[k]*1000),actual_ms=float(ms[k]),fixed=int(fixed[k]),
              observe_ms=float(t('observe')[k]/1000),decide_ms=float(t('decide')[k]/1000),
              total_ms=float(t('total')[k]/1000))for k in (0,1,2,3,58,59,60,61,62)]
    fields={}
    for i,j,title in [(0,t.num,'all'),(0,8,'first_eight'),(8,60,'settling'),(60,t.num,'remaining')]:
        fields[title]=dict(n=j-i,physics=int(fixed[i:j].sum()),irregular=int((fixed[i:j]!=1).sum()),
            highest=int(fixed[i:j].max()),unscaled_ms=distribution(ms[i:j]),duration=float(t('delta')[i:j].sum()))
    return dict(first=starts,windows=fields,facts=q)
def review(protocol,label):
    root=envroot('SKUL_EVIDENCE');jobs=read(root/'work'/(slug(protocol)+'.json'))['jobs']
    tracks={};data={};dist={}
    for job in jobs:
        name=job[0];d=root/'实验'/name
        t=Trace(d/'slot01')
        tape=job[job.index('--tape')+1]
        tapetest(t,root/'实验'/tape[6:]);k=t.end['case']
        record=monitor(t);tracks.setdefault(k,{})[name]=t
        data[name]=record
        slot=t.slot/'transitions-000.tsv'
        if slot.exists():record['load']=intervals(slot,t)
        a=record['windows']
        print(name,round(a['first_eight']['unscaled_ms']['maximum'],1),a['first_eight']['physics'],a['all']['physics'],
          a['all']['irregular'],a['remaining']['irregular'],t.latest['hp'],t.latest['damage'])
    for case,group in tracks.items():
        for (n,x),(m,y) in combinations(group.items(),2):
            dist[n+'~'+m]=intrinsic(x,y)
    dest=root/'核验'/slug(label);dest.mkdir()
    save(dest/'timer.json',data);save(dest/'pairs.json',dist)
    print('PASS reference checks',len(data),len(dist))
if __name__=='__main__':review(*sys.argv[1:3])
