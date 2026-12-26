"""Action-only time sensitivity after a credible deletion contrast.
Change exactly one complete held interval, keep all other command bits untouched.
"""
import dash_study as base_study
from dash_effect import digest_pair,matches,window,effect,ledger,describe
from dash_study import header,command,Trace,DASH,HORIZONS
from engine_run import *
from fidelity import tapetest
from collections import defaultdict,Counter
import numpy as np,random

OFFSETS=(0,-6,6,-3,3)
def shifted(v,i,j,amount):
    out=v.copy();must(0<i<j<=len(v)and not v[i-1]&DASH and np.all(v[i:j]&DASH),'original pulse')
    if j>=len(v)or v[j]&DASH:return None,'right censored'
    a=i+amount;b=j+amount
    if a<1 or b>=len(v):return None,'boundary'
    out[i:j]&=~DASH
    if np.any(out[a-1:b+1]&DASH):return None,'another dash'
    out[a:b]|=DASH
    must(not np.any((v^out)&~DASH)and np.count_nonzero(v&DASH)==np.count_nonzero(out&DASH),'only move one bit interval')
    return out,None
def scripts():
    return {**base_study.versions(),'timing_window.py':sha(Path(__file__))}
def plan(prior,tag,until):
    e=envroot('SKUL_EVIDENCE');q=e/'核验'/(slug(prior)+'.json');data=read(q)
    protocol=e/'work/dash_replays25.json';p=read(protocol)
    must(data['tape_plan']==sha(protocol) and p['audit']==base_study.versions(),'deletion identity')
    build=next(iter(p['versions']));v=header(build,p['panel'],until)
    must(v['versions']==p['versions']and v['extra_design']==p['extra_design'],'same actor and panel')
    path=e/'work'/(slug(tag)+'-actions');path.mkdir()
    rng=random.Random('Local action timing and two replicas, predeclared offsets in controls')
    all0={}
    for index,input0 in enumerate(p['inputs']):
        case=input0['case'];decision=data['cases'][case];keep=decision.get('windows',{}).get('60',{}).get('accepted',False)
        row=all0[case]=dict(base=input0['source'],eligible=bool(keep),instances=[],unavailable={})
        if not keep:continue
        t=Trace(e/'实验'/input0['source']/'slot01')
        must(input0['tape']==sha(t.recording/'actions.bin')and t.num==input0['frames'],'autonomous source')
        focus=input0['selected']['index'];j=input0['stop'];end=input0['end']
        must(focus==decision['index']and focus>=30 and end>=focus+60,'previous positive test')
        raw=t('mask')[:end].astype('<i4');row.update(start=focus,stop=j,extent=end)
        files={}
        for shift in OFFSETS:
            mask,reason=shifted(raw,focus,j,shift)
            if reason:row['unavailable'][shift]=reason;continue
            file=path/(case+'_d'+str(shift)+'.bin')
            with file.open('xb')as f:f.write(mask.tobytes())
            files[shift]=file
        if 0 not in files or len(files)<2:continue
        order=list(files);rng.shuffle(order)
        for r,delta in enumerate(order+order[::-1]):
            name=slug(f'{tag}_{index}_{r}')
            cmd=command(name,case,build,p['panel'],end,files[delta]);v['jobs'].append(cmd)
            v['input_sha'][name]=sha(files[delta]);v['roles'][name]='d'+str(delta)
            row['instances'].append(dict(label=name,delta=delta))
    v.update(audit=scripts(),earlier=prior,observed=sha(q),assignments=all0,tape_plan=sha(protocol),accounting_only=not v['jobs'],
        purpose='Cases retained by prior 60-control agreement, independent of signs. Shift a single press by 3 or 6 updates in each direction, two fresh repeats per timing. Keep response to changed commands, not only cases entering a dash. Compare windows anchored six updates before the original decision. No request to change the actor.')
    save(e/'work'/(tag+'.json'),v)
    print('LOCKED',len(v['jobs']),[(k,q['eligible'],q['unavailable'])for k,q in all0.items()if q['eligible']])
def pulse(rep,k):
    if k>=rep.num:return dict(edge=None,position=k,action=None)
    now=ledger(rep)['action']
    return dict(edge=bool(int(rep('pressed')[k])&DASH),position=k,
       action=bool(np.any(now[k+1:k+4]==1))if k+4<=rep.num else None,
       already=bool(now[k]==1),suggested=bool(int(rep('proposed')[k])&DASH))
def analyze(e,record,code,plan0,jobs):
    ref=Trace(e/'实验'/record['base']/'slot01');i=record['start'];j=record['stop'];end=record['extent']
    v=ref('mask')[:end].astype('<i4');seen=defaultdict(list);measurements={}
    for instance in record['instances']:
        label=instance['label'];delta=instance['delta'];a=i+delta;boundary=min(i,a)
        cmd=jobs[label];material=Path(cmd[cmd.index('--tape')+1])
        undo,problem=shifted(v,i,j,delta)
        must(not problem and sha(material)==plan0['input_sha'][label]and undo.tobytes()==material.read_bytes(),'mask contents')
        tr=Trace(e/'实验'/label/'slot01')
        must(tr.end['mode']=='full'and tr.spec['case']==ref.spec['case']and tr.spec['options']['frames']==end,'profile')
        tapetest(tr,material)
        m=describe(tr,code);before=digest_pair(ref,tr,min(tr.num,end if not delta else boundary+1))
        m.update(pulse=pulse(tr,a),boundary=boundary,prefix=matches(before,boundary+1,True),precomparison=before)
        seen[delta].append((label,tr));measurements[label]=m
    must(0 in seen and all(len(p)==2 for p in seen.values()),'replication')
    order=[0]+sorted(d for d in seen if d);analysis={}
    for delta in order:
        ids=seen[delta];first,other=[q for _,q in ids]
        pair=digest_pair(first,other,min(first.num,other.num))
        m=[measurements[k]for k,q in ids];bad=any(any(z['checks'].values())for z in m)
        pressed=all(z['pulse']['edge']for z in m);aligned=all(z['prefix']for z in m)
        group=analysis[delta]=dict(ids=[q for q,t in ids],safety=not bad,edge=pressed,aligned=aligned,
            timing=[q['pulse']for q in m],repeats=pair,scores={})
        for h in HORIZONS:
            # Start six controls before the chosen press, stop h controls after it.
            raw=[window(tr,i-6,h+6)for name,tr in ids]
            prior=all(matches(q['precomparison'],i+h)for q in m)if delta==0 else analysis[0]['scores'][h]['accepted']
            stable=all(v is not None for v in raw)and matches(pair,i+h)
            ok=(prior and stable and pressed and aligned and not bad)
            extra=effect(raw[0],analysis[0]['scores'][h]['absolute'][0])if ok and delta!=0 else None
            group['scores'][h]=dict(accepted=bool(ok),reference=bool(prior),stable=bool(stable),absolute=raw,difference=extra)
    return dict(episodes=measurements,groups=analysis)
def review(key,out):
    e=envroot('SKUL_EVIDENCE');path=e/'work'/(slug(key)+'.json');q=read(path)
    must(q['audit']==scripts() and q['observed']==sha(e/'核验'/(q['earlier']+'.json'))and
         q['tape_plan']==sha(e/'work/dash_replays25.json'),'registry')
    jobs={z[0]:z for z in q['jobs']}
    planned=[v for row in q['assignments'].values()for v in row['instances']]
    must(len(jobs)==len(planned)==len(q['jobs'])and set(jobs)=={v['label']for v in planned}and
         all(q['roles'][v['label']]=='d'+str(v['delta'])for v in planned),'all scheduled runs')
    for record in q['assignments'].values():
        labels=[v['label']for v in record['instances']]
        times=[v['delta']for v in record['instances']]
        must([k for k in jobs if k in labels]==labels and times==times[::-1],'order changed')
    result={};count=Counter()
    for case,record in q['assignments'].items():
        if not record['instances']:continue
        y=analyze(e,record,next(iter(q['versions'].values())),q,jobs)
        result[case]=y
        for delta,z in y['groups'].items():
            count['times']+=1
            if delta:count['modified']+=1
            primary=z['scores'][60]
            if primary['accepted']:
                count['pass']+=1;count['pass_modified']+=int(delta!=0)
            print(case,delta,z['aligned'],z['edge'],primary['accepted'],primary['difference'])
    save(e/'核验'/(slug(out)+'.json'),dict(source=sha(path),program=sha(Path(__file__)),series=result,assignments=q['assignments'],
       trials=len(jobs),totals=count,scope='A shift is an input-only intervention on fixed future commands. At each horizon a change is reported only if the new unshifted reference and both arms agree internally. Attack duration is an indicator, not a hit count. Differences are shifted minus reference, except avoided damage which is reference taken minus shifted taken.'))
    print('CHECKED',len(jobs),dict(count))
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(sys.argv[2],sys.argv[3],float(sys.argv[4]))
    else:review(*sys.argv[1:3])
