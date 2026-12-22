"""Compare paced controls, scripted replays, and live-clock sessions without conflating them."""
from time_review import *
from contact_review import proof
from itertools import groupby
import gzip
def sticks(a,bit):
    down=(a('held').astype(np.int32)&bit)>0
    ask=(a('proposed').astype(np.int32)&bit)>0
    result={}
    for name,data in [('applied',down),('proposal',ask)]:
        edges=np.diff(np.r_[0,data.astype(int),0])
        answer=[]
        for start,end in zip(np.flatnonzero(edges==1),np.flatnonzero(edges==-1)):
            answer.append(dict(tick=int(start),ticks=int(end-start),logic_s=float(a('delta')[start:end].sum()),
                wall_ms=float((a('endstamp')[end-1]-a('stamp')[start])*1000/a.frequency)))
        result[name]=dict(count=len(answer),steps=int(data.sum()),max_hold=max([v['ticks']for v in answer]or[0]),first=answer[:15])
    return result

def stages(a):
    p=a.slot/'states.jsonl.gz'
    heard=0;last=None;observed=[]
    with gzip.open(p,mode='rt',encoding='utf-8-sig')as f:
        for line in f:
            row=json.loads(line);heard+=1
            state=(row['chapter'],row['room'],row['map'],row['skull'],row['nextSkull'])
            if last is None or state!=last:
                observed.append([row['frame'],*state])
            last=state
    return dict(reports=heard,first_sample_with_encounter=next((item[0]for item in observed if 'Chapter'in item[1]and item[3]),None),
           transitions=observed[:64],n_changes=len(observed))
def context(t):
    v=launch_record(t);steps=t('fixedNext')-t('fixed')
    v['physics_when_paused']=dict(paused=int(np.count_nonzero(t('speed')==0)),
                     none_while_running=count((t('speed')!=0)&(steps==0)),multiple_while_running=count((t('speed')!=0)&(steps>1)))
    cb=proof(t.slot);must(cb['complete']and t.num==cb['frames'],'cadence')
    v.update(callbacks=cb,observed=stages(t),use=sticks(t,2048),confirm=sticks(t,4096))
    return v
def timelines(key,out):
    e=envroot('SKUL_EVIDENCE');root=e/'实验';series=read(e/'work'/(slug(key)+'.json'))
    reference={};table={};effects={}
    for cmd in series['jobs']:
        label=cmd[0];p=root/label/'slot01';t=Trace(p)
        v=context(t)
        case=v['case'];table[label]=v
        if cmd[cmd.index('--mode')+1]=='auto':reference[case]=label
        elif '--tape'in cmd:
            prev=cmd[cmd.index('--tape')+1]
            must(prev.startswith('@runs/'),'source')
            script=root/prev[6:];tapetest(t,script)
            prior=script.parent.parent.name
            a=Trace(script.parent)
            effects[label]=dict(anchor=prior,stats=intrinsic(a,t))
        print(label,v['frames'],round(v['hz'],1),v['observed']['first_sample_with_encounter'],
              v['firsts']['room'],v['endpoint']['room'],v['endpoint']['damage'],v['use']['applied']['max_hold'],v['use']['proposal']['max_hold'])
    d=e/'核验'/slug(out);d.mkdir()
    save(d/'timelines.json',table);save(d/'contrasts.json',effects)
    save(d/'keys.json',dict(at=stamp(),source=sha(e/'work'/(key+'.json')),analyzer=sha(Path(__file__))))
    print('PASS trajectories',len(table),'matched scripts',len(effects))
if __name__=='__main__':timelines(sys.argv[1],sys.argv[2])
