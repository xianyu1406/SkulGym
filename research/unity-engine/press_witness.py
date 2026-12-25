"""Diagnostic build. Read the input library's stored float after the same callback as
the double-press flag. No modifications to clock calculations, thresholds or key state.
All test scripts are private, local and intentionally separate from autonomous data.
"""
from engine_run import *
from build_wait_probe import make_poll
from build_probe import make,replace,before,after
from build_cadence import rewrite
from async_wait_plan import arm
from precision_review import timestamp_variants,Trace,table
from collections import Counter
import numpy as np

def inject(folder,v):
    make_poll(folder,v)
    def instrument(s):
        s=before(s,'        static Func<OneAxisInputControl,bool> flag;',
                '        static Func<PlayerAction,float> pressedAt;\n')
        s=after(s,'            var p=Expression.Parameter(typeof(OneAxisInputControl),"value");','''
            var a=Expression.Parameter(typeof(PlayerAction),"action");
            var stamp=AccessTools.Field(typeof(PlayerAction),"lastPressedTime");
            if(stamp==null||stamp.FieldType!=typeof(float))throw new InvalidDataException("press time schema");
            pressedAt=Expression.Lambda<Func<PlayerAction,float>>(Expression.Field(a,stamp),a).Compile();''')
        return before(s,'                observed[i]=null;','''                row[99+i]=item==null?-1d:(double)pressedAt(item);
''')
    names=' '.join('pressedAt'+str(i)for i in range(18))
    rewrite(folder/'src/InputCheck.cs',instrument)
    rewrite(folder/'src/BenchCore.cs',lambda s:replace(s,'skullKey secondKey";','skullKey secondKey '+names+'";'))
def build(tag,prior,inventory):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    ref=d/'builds'/slug(prior);v=read(ref/'calls.json');i=e/'核验'/(slug(inventory)+'.json')
    must(v['source']==sha(i) and v['library']==sha(ref/'bin/SkulGym.dll') and
         read(i)['program']==sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll'),'base')
    dest=make(tag,lambda b:inject(b,read(i)))
    before0=read(ref/'manifest.json')['sources'];current=read(dest/'manifest.json')['sources']
    diff=sorted(k for k in before0 if before0[k]!=current.get(k))
    must(sorted(before0)==sorted(current) and diff==['BenchCore.cs','InputCheck.cs'],'unexpected modification')
    save(dest/'witness.json',dict(base=sha(ref/'manifest.json'),modified=diff,assembly=sha(d/'content/Skul_Data/Managed/InControl.dll'),
        source=sha(Path(__file__)),program=sha(dest/'bin/SkulGym.dll'),clock=current['SimulationClock.cs']))
    print('IDENTICAL CLOCK',current['SimulationClock.cs'],diff)
def synthetic(n,phase):
    # Four movement bits, each on for one sample in every 30. Never press opposite directions together.
    v=np.zeros(n,dtype='<i4')
    for k,p in enumerate((2,9,16,23)):v[(p+phase)%30::30]=1<<k
    return v
def plan(tag,name,until):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');t=e/'work'/(slug(tag)+'.json')
    b=d/'builds'/slug(name);v=read(b/'witness.json')
    must(not t.exists() and time.time()<until<=time.time()+86400 and v['source']==sha(Path(__file__)) and
         sha(b/'bin/SkulGym.dll')==v['program'],'fresh protocol')
    roles={};jobs=[];digests={}
    for i,(style,n)in enumerate([('regular',14400),('natural',67200),('regular',14400),('natural',67200)]):
        label=slug(tag+'_'+str(i));roles[label]=style
        row=[label,'--case','castle','--mode','full'if style=='regular'else'auto','--build',name,'--frames',str(n),'--batch','960',
             '--threads','1','--extra',json.dumps(arm('required'),separators=(',',':'))]
        if style=='regular':
            q=e/'work'/(label+'.bin')
            with q.open('xb')as f:f.write(synthetic(n,i).tobytes())
            row+=['--tape',str(q)];digests[label]=sha(q)
        jobs.append(row)
    spec=dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),
       versions={name:v['program']},design=sha(e/'基准/design02.json'),jobs=jobs,roles=roles,input_sha=digests,
       witness=sha(b/'witness.json'),audit={k:sha(here/k)for k in ('press_witness.py','precision_review.py','async_wait_plan.py')},
       purpose='Independent mechanism check after two discrepancies. Read the native stored press time on every pressed key. Compare exact bit patterns by arithmetic variant and time-derived half-second double flags. Exclude the first unpaired press for flag analysis. Count all disagreements, including controls away from the boundary. No old result relabeled. No speed or win claims.')
    save(t,spec);print('FROZEN',len(jobs),sum(int(j[j.index('--frames')+1])for j in jobs))
def compare(at,actual,reported,origin):
    must(len(actual)==len(at)==len(reported) and np.all(np.isfinite(actual)) and np.all(actual>=0),'native presses')
    samples=timestamp_variants(at,origin)
    conflicts=Counter();totals=Counter()
    all_dt=np.diff(actual)
    flag=reported[1:]
    d=np.diff(at)
    totals.update(presses=len(at),paired=len(d),negative=int((all_dt<0).sum()),native_flag_error=int(np.sum((all_dt<.5)!=flag)),
        at30=int(np.sum(d==30)),double30=int(np.sum((d==30)&flag)),off_boundary=int(np.sum(((d<30)!=flag)&(d!=30))))
    for k,x in samples.items():
        conflicts[k+'_timestamp']+=int(np.sum(actual.view('<u4')!=x.view('<u4')))
        conflicts[k+'_flag']+=int(np.sum((np.diff(x)<.5)!=flag))
    interesting=(np.diff(samples['round_end'])<.5)!=(np.diff(samples['step_first'])<.5)
    totals['discriminating']+=int(interesting.sum())
    cases=[]
    for j in np.flatnonzero(interesting):
        cases.append(dict(first=int(at[j]),second=int(at[j+1]),observed=bool(flag[j]),native_delta=float(all_dt[j]),
                 deltas={k:float(v[j+1]-v[j]) for k,v in samples.items()}))
    return totals,conflicts,cases
def check(home,expected,version):
    from fidelity import tapetest,result
    t=Trace(home/'slot01');safe=read(home/'safety.json')
    must(not safe['faults']and safe['no_clients']and safe['original_binaries_unchanged']and safe['save_unchanged'],'open')
    must(read(t.slot/'admission.json')['dll']==version and t.spec['options']['extra']==arm('required'),'unexpected treatment')
    epoch=t.slot/'epoch-000.tsv';meta=table(epoch);origin=float(meta['unscaledStart'])
    must(meta['frames']==t.num,'timeline')
    if expected:
        q=envroot('SKUL_EVIDENCE')/'work'/(home.name+'.bin')
        must(sha(q)==expected,'synthetic');tapetest(t,q)
    counts=Counter();conflicts=Counter();cases=[]
    mask=t('pressed').astype('<i4');flag=t('inputDouble').astype('<i4')
    counts.update(double_without_edge=int(np.count_nonzero(flag&~mask)),frames=t.num)
    f=t.facts()['checks']
    for k in ('held_errors','unread','bind_errors','gaps','sensor_errors'):counts[k]+=f[k]
    for i in range(18):
        at=np.flatnonzero(mask&(1<<i))
        if not len(at):continue
        v=t('pressedAt'+str(i))[at]
        must(np.array_equal(v,v.astype('<f4')),'single precision observation')
        c,z,a=compare(at,v.astype('<f4'),(flag[at]&(1<<i))!=0,origin)
        counts.update(c);conflicts.update(z);cases.extend(dict(x,bit=i)for x in a)
    return dict(origin=origin,total=counts,conflicts=conflicts,cases=cases,terminal=t.end['terminal'],pressure=result(home)['resource']['pressure'],
        meter=sha(t.slot/'meter-000.f64'),epoch=sha(epoch),controller=t.facts()['tape'])
def review(tag,out):
    e=envroot('SKUL_EVIDENCE');q=e/'work'/(slug(tag)+'.json');p=read(q)
    must(all(sha(here/a)==h for a,h in p['audit'].items()),'preregistered analysis')
    observed={};all0=Counter();all1=Counter()
    for row in p['jobs']:
        label=row[0];v=check(e/'实验'/slug(label),p['input_sha'].get(label),p['versions'][row[row.index('--build')+1]])
        observed[label]=dict(v,role=p['roles'][label]);all0.update(v['total']);all1.update(v['conflicts'])
        print(label,v['terminal'],dict(v['total']),dict(v['conflicts']))
    save(e/'核验'/(slug(out)+'.json'),dict(protocol=sha(q),observations=observed,totals=all0,conflicts=all1,
       scope='Only valid for the compiled clock, observed native library and Unity runtime. Half-second flags are not proof of character actions.'))
    print('DIRECT OBSERVATION',dict(all0),dict(all1))
if __name__=='__main__':
    a=sys.argv
    if a[1]=='build':build(*a[2:5])
    elif a[1]=='plan':plan(a[2],a[3],float(a[4]))
    elif a[1]=='review':review(*a[2:4])
    else:raise ValueError(a[1])
