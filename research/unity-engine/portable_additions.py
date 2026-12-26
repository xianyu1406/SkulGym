"""Local derivation only. Export anonymous intervals without key IDs, seeds or game state."""
from engine_run import *
from decision_pass import strict_int,prepare
from repeat_review import epoch
from time_review import Trace
from cohort_contract import Segment,combine
from cohort_example import reconstruct
from repeat_example import compare
import numpy as np
from statistics import geometric_mean

def emit(target,value):
    if target.exists():must(read(target)==value,'changed portable data')
    else:save(target,value)
def held_intervals(t):
    events=[];origin,alternate,_=epoch(t)
    held,prior,flag=[strict_int(t(k))for k in ['held','inputLast','inputRepeat']]
    must(not prior[0]and not np.any(flag&~held),'hold coverage')
    for i in range(18):
        active=(held&(1<<i))!=0
        boundaries=np.flatnonzero(active&((prior&(1<<i))==0))
        for p in boundaries:
            end=int(p)+1
            while end<t.num and active[end]and prior[end]&(1<<i):end+=1
            pattern=np.flatnonzero(flag[p:end]&(1<<i)).tolist()
            if end-p<40:
                must(not pattern,'short interval had a repeat')
                continue
            events.append([origin,alternate,int(p),end-int(p),pattern])
    return events

def holds(name):
    e=envroot('SKUL_EVIDENCE');src=e/'核验'/(slug(name)+'.json');values=read(src)
    rows=[]
    for key,v in values['files'].items():
        h=e/'实验'/slug(key)/'slot01';t=Trace(h)
        must(sha(h/'meter-000.f64')==v['source']and epoch(t)[2]==v['time'],'hold source')
        rows+=held_intervals(t)
    rows.sort()
    result=compare(rows);q=values['methods']
    must(result['events']==q['primary']['repeated']and result['equal']==q['primary']['at_deadline'],'label counts')
    for short,m in [('local','primary'),('strict','strict'),('alternate','alternate_clock'),('early_rounding','intermediate')]:
        must(result[short]==q[m]['conflicts'],'hold calculation '+short)
    emit(here/'data/hold-intervals.json',dict(intervals=rows,expected=result,
        rule='Each row is a single observed uninterrupted hold lasting at least 40 ticks. Two local time offsets in seconds, relative initial tick, number of ticks and offsets with a native repeat. No key ID, action sequence or absolute time.'))
    print('HOLD CHECK',len(rows),result)

def parallel(out,names):
    e=envroot('SKUL_EVIDENCE');examples=[];receipts={};versions={};original={};all_times=[]
    for name in names:
        p=e/'核验'/(slug(name)+'.json');x=read(p);versions[name]=sha(p)
        for row in x['reports']:
            h=e/'实验'/slug(row['tag']);path=h/'timing.json';times=read(path)
            must(not row['flagged']and row['verdict']=='admit'and len(times['records'])==row['n'],'verified cohort')
            start=min(z['records'][0]['monotone_begin']for z in times['records'])
            slots=[];used=[]
            for record in sorted(times['records'],key=lambda v:v['slot']):
                j=record['slot']
                must(j==len(slots)+1 and len(record['records'])==1,'one fresh segment')
                a=record['records'][0];truth=row['rows'][j-1]
                u=0
                if x['phase']!='fixed':
                    ctl=prepare(h/('slot%02d'%j))
                    must(ctl['ledger']==truth['ledger']and ctl['control_path']==truth['actions'],'measured game actions')
                    u=ctl['live']['fighting']['n']
                must(truth['frames']==a['frames']and truth['terminal']==a['terminal'],'duration')
                slots.append([a['monotone_begin']-start,a['monotone_end']-start,a['frames'],u,a['terminal']])
                used.append([j,u])
            size=row['n'];act=row['inclusive'];total=row['launcher_s']+row['waited']
            cohort=combine([Segment(i+1,*t)for i,t in enumerate(slots)],expected_width=size,inclusive=act,dispatch=total)
            must(cohort['controls']==row['inputs']and cohort['usable']==row['usable'],'disjoint input accounting')
            for k in ('active','control_hz','inclusive_hz','overlap','combat_hz','combat_inclusive','dispatch_hz','dispatch_combat'):
                must(math.isclose(cohort[k],row[k],rel_tol=1e-10,abs_tol=1e-7),'different service time '+k)
            group=x['phase']+'_'+row['case']
            label=row['tag'];must(label not in receipts,'duplicate client group')
            receipts[label]=dict(timing=sha(path),work=used,controller=row['programs'][0],cohort=cohort)
            examples.append([group,slots,act,total,size])
            if group in original:must(original[group]==x['statistics'][row['case']],'conflicting runs')
            original[group]=x['statistics'][row['case']]
            all_times.append(dict(group=group,width=size,shortfall=cohort['active']-cohort['occupancy'][-1],
                   startup=row['boot']['median'],reset=row['reset']['median'],preflight=row['waited'],unused_fraction=1-cohort['overlap']))
    reduced=reconstruct(examples)
    for key,by_width in reduced['rates'].items():
        for size,v in by_width.items():
            check=original[key][size]
            for m,n in [('efficiency','efficiency'),('controls','control_hz'),('speed','gain'),('usable','combat_hz'),('combat','combat_gain')]:
                got,expected=v[m],check[n]
                must(got is None and expected is None or got is not None and expected is not None and math.isclose(got,expected,rel_tol=1e-10),'aggregate check')
    data=here/'data/parallel-work.json'
    emit(data,dict(groups=examples,expected=reduced['overall'],rule='Group, segments by parallel lane, seconds incl. client lifecycle, seconds also incl. admission and launcher, width. Per segment relative begin/end, completed controls, usable samples counted in autonomous data only, terminal cause.'))
    save(e/'核验'/(slug(out)+'.json'),dict(sources=versions,dataset=sha(data),producer=sha(Path(__file__)),independent=sha(here/'cohort_contract.py'),
         means=reduced,receipts=receipts,waits=all_times,scope='No queue time for held requests or offline review in per-launch rates. Older trials and declined starts reported separately.'))
    print('COHORT CHECK',reduced['overall'])
if __name__=='__main__':
    if sys.argv[1]=='holds':holds(sys.argv[2])
    else:parallel(sys.argv[2],sys.argv[3:])
