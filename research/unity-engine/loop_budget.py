"""Attribute residual costs with paired and autonomous observations on the final clock.
PlayerLoop phase windows overlap controller and pacing slices; never sum across clocks.
"""
from engine_run import *
from service_review import service
from async_wait_plan import arm
from fidelity import Trace,tapetest
from confirm_review import summarized
from block_review import interval
from collections import Counter,defaultdict
import csv,numpy as np

def modes(on):
    v=arm('required')
    if on:v['LAB_LOOP']='1'
    return v
def plan(label,build,until):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');slug(label);slug(build)
    base=e/'work/layerfast01.json';p=read(base)
    folder=d/'builds'/build;meta=read(folder/'manifest.json')
    must(meta['sources']['LoopProbe.cs']==sha(here/'probe/LoopProbe.cs')and meta['dll']==sha(folder/'bin/SkulGym.dll')and
         time.time()<until<=time.time()+86400 and p['design']==sha(e/'基准/design02.json'),'clock and source')
    jobs=[];roles={};inputs={};groups=[]
    cases=[(v['case'],v['requested'],f"layerfast01_{v['sequence']:02d}_auto")for v in p['fixtures']]+[('castle',120000,None),('mirror',72000,None)]
    for j,(case,n,src)in enumerate(cases):
        order=[0,1,1,0]if j%2==0 else[1,0,0,1]
        if not src:order=[1]
        if src:
            h=e/'实验'/src/'slot01';tape=h/'actions.bin'
            must(tape.stat().st_size==n*4 and read(h.parent/'manifest.json')['options']['case']==case,'phase tape')
        names=[]
        for i,on in enumerate(order):
            name=slug(f'{label}_{j}_{i}');names.append(name)
            cmd=[name,'--build',build,'--case',case,'--mode','full'if src else'auto','--threads','1','--frames',str(n),'--batch','960',
                 '--extra',json.dumps(modes(on),separators=(',',':'))]
            if src:cmd+=['--tape','@runs/'+src+'/slot01/actions.bin'];inputs[name]=sha(tape)
            jobs.append(cmd);roles[name]='probe'if on else'control'
        groups.append(dict(case=case,n=n,tape=src,jobs=names))
    spec=dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),capacity=sha(here/'capacity.py'),guard=sha(here/'resources.py'),
       versions={build:meta['dll']},jobs=jobs,roles=roles,input_sha=inputs,design=p['design'],groups=groups,original=sha(base),
       audit={n:sha(here/n)for n in ('loop_budget.py','probe/LoopProbe.cs','service_review.py','async_wait_plan.py')},
       purpose='Compare marker overhead on the four historical engineering controls in balanced pairs and attribute current Unity stages on two new autonomous starts. Preserve all original callbacks. Markers measure inclusive times, including managed observers and waits, without double counting across instruments. No stage removal, training or victory claims.')
    save(e/'work'/(label+'.json'),spec);print('FROZEN',len(jobs),len(groups))
def phases(p,n,hz):
    with p.open(encoding='utf-8-sig')as f:lines=list(csv.DictReader(f,delimiter='\t'))
    names=[r['stage']for r in lines]
    must(len(names)==116 and len(set(names))==len(names),'unexpected phase order')
    must(all(int(r['frequency'])==hz and r['intact']=='True'and 0<=int(r['max'])<=int(r['ticks']) and int(r['calls'])>=0 for r in lines),'order or timing')
    rows={r['stage']:dict(calls=int(r['calls']),total_s=int(r['ticks'])/hz,per_control_us=int(r['ticks'])*1e6/(n*hz),worst_us=int(r['max'])*1e6/hz)for r in lines}
    return dict(source=sha(p),order=hashlib.sha256('\n'.join(names).encode()).hexdigest(),readings=rows,
        top=sorted(rows,key=lambda name:rows[name]['total_s'],reverse=True)[:16],total_s=sum(q['total_s']for q in rows.values()))
def average(group):
    keys=set(group[0]['phase']['readings'])
    n=sum(q['actual']for q in group)
    items={k:sum(q['phase']['readings'][k]['total_s']for q in group)*1e6/n for k in keys}
    return dict(inputs=n,main_phases=sorted(items.items(),key=lambda v:(-v[1],v[0]))[:18],unattributed_us=sum(q['wall']*1e6 for q in group)/n-sum(items.values()))
def audit(tag,output):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(tag)+'.json');s=read(p);raw={};paired=[];flags=[]
    must(all(sha(here/k)==v for k,v in s['audit'].items()),'methods')
    order=set()
    for g in s['groups']:
        variants=defaultdict(list)
        for label in g['jobs']:
            d=e/'实验'/slug(label);h=d/'slot01';t=Trace(h);opt=t.spec['options'];b=s['roles'][label]=='probe'
            must(opt['extra']==modes(b)and opt['case']==g['case']and opt['frames']==g['n'],'assignment')
            z,_=service(d)
            must(z['controlled_inputs']==z['callback_count']==t.num and z['programs']==[s['versions'][opt['build']]],'callbacks and binary')
            if g['tape']:
                tape=e/'实验'/g['tape']/'slot01/actions.bin';must(sha(tape)==s['input_sha'][label],'input')
                tapetest(t,tape)
            else:must(not t.facts()['checks']['proposed_diff'],'autonomous controller')
            problems=z['resources']['pressure']or z['sentinels']['query_faults']or t.latest.get('why')=='no progress'
            if problems:flags.append(label)
            f=h/'loop-000.tsv';must(f.is_file()==b,'phase file')
            phase=phases(f,t.num,t.frequency)if b else None
            if phase:order.add(phase['order'])
            raw[label]=dict(case=g['case'],actual=t.num,phase=phase,fixed=z['fixed_steps'],rate=z['effective_active_hz'],wall=z['wall_active'],
              live=not bool(g['tape']),controller_us=float(t('agentTotal').mean()),pressure=z['resources']['pressure'],terminal=t.end['terminal'],
              inputs=sha(t.recording/'actions.bin'),source=sha(h/'meter-000.f64'))
            variants[b].append(t)
        if g['tape']:
            common=min(t.num for arr in variants.values()for t in arr)
            def mean(k):
                return statistics.geometric_mean(common*t.frequency/float(t('endstamp')[common-1]-t('stamp')[0])for t in variants[k])
            pairs=[summarized(a,b)for a in variants[False]for b in variants[True]]
            paired.append(dict(case=g['case'],prefix=common,ratio=mean(True)/mean(False),pairs=pairs,flagged=any(v in flags for v in g['jobs'])))
    must(len(order)==1,'phase list changed')
    by={k:average([q for q in raw.values()if q['phase']and q['live']==live])for k,live in [('tape',False),('auto',True)]}
    ratio=interval([q['ratio']for q in paired])
    save(e/'核验'/(slug(output)+'.json'),dict(registered=sha(p),jobs=raw,matched=paired,ratio=ratio,by_mode=by,flagged=flags,
      scope='Inclusive PlayerLoop markers and control slices can overlap. No uninstrumented phase timings, allocation attribution or safe-to-delete conclusions. Differences outside a case and its timing contexts may be large.'))
    for name,g in by.items():print(name,g['inputs'],[(k.split('/')[-1],round(v,1))for k,v in g['main_phases'][:8]])
    print('PAIRED',ratio,'flags',flags)
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(sys.argv[2],sys.argv[3],float(sys.argv[4]))
    else:audit(*sys.argv[1:3])
