"""Measure time interpolation using a single, identical, observed input prefix."""
from engine_run import *
from build_probe import after,before,replace
from transition_intervals import records,summarize
from transition_study import overlay
import struct,math
import numpy as np

FILES=('interval_trial.py','transition_intervals.py','support/TransitionReads.cs.in','support/IntervalSource.cs.in','actor_pairs.py')
ENVIRONMENT=('LAB_PHASE_SETTING','LAB_PHASE_KEYS','LAB_PHASE_RECORD','LAB_TRANSITION_READS')
TARGETS=('AgentLink.cs','TransitionReads.cs','IntervalSource.cs')
N=6624

def edit(src):
    out=overlay(src)
    s=before(out['AgentLink.cs'].decode('utf8'),'ActorReceipt.Begin(instance,episodeFrame,room);',
             'IntervalSource.Enter(episodeFrame);')
    s=after(s,'mask=Pilot.Plan(s);','mask=IntervalSource.Apply(episodeFrame,mask);')
    s=after(s,'if(command.op=="auto")ActorReceipt.End(episodeFrame,room);','if(command.op=="auto")IntervalSource.End(episodeFrame);')
    must(s.count('TransitionReads.Close();')==2,'close')
    out['AgentLink.cs']=s.replace('TransitionReads.Close();','IntervalSource.Close();TransitionReads.Close();').encode('utf8')
    out['TransitionReads.cs']=replace(out['TransitionReads.cs'].decode('utf8'),'return delta;',
                                       'return IntervalSource.Value(kind,delta);').encode('utf8')
    out['IntervalSource.cs']=(here/'support/IntervalSource.cs.in').read_bytes()
    return out
def inputs(e,tag,stage,prior,write):
    must(stage in ('replicate','candidate')and bool(prior)==(stage=='candidate'),'arm')
    path=e/'核验/fade_cross27_transitions.json';s=read(path)
    must(s['approved']and all(t['inspect']['long_spans']>0 for t in s['rows']),'crossing')
    label='fade_cross27_00';origin=e/'实验'/label/'slot01'
    proof=e/'work/fade_cross27-receipts'/(label+'.verified.json')
    mask=origin/'actions.bin'
    original=read(proof)
    must(s['rows'][0]['measurement']['evidence']==sha(proof)and original['measurement']['actions.bin']==sha(mask)
         and original['actual']==38400 and original['case']=='castle','inputs')
    raw=mask.read_bytes()[:N*4];dest=e/'实验'/(tag+'_sequence')/'buttons.bin'
    if write:
        dest.parent.mkdir()
        with dest.open('xb')as f:f.write(raw)
    must(len(raw)==N*4 and dest.read_bytes()==raw,'prefix')
    basis=None;arms=['reference','original','original','reference']
    if prior:
        f=e/'核验'/(slug(prior)+'_interval.json');q=read(f)
        must(q['technical'] and q['extend']and q['stage']=='replicate' and
            read(e/'work'/(prior+'.json'))['parameters']['stream']==sha(dest),'extension')
        basis=sha(f);arms=['logical','logical']
    return [('castle',N,arm)for arm in arms],dict(source=sha(path),origin=sha(mask),stream=sha(dest),approval=basis)

def switches(s,r,e):
    tape=e/'实验'/(slug(s['tag'])+'_sequence')/'buttons.bin'
    must(sha(tape)==s['parameters']['stream']and r['variant']in ('reference','original','logical'),'frozen tape')
    if s['prior']:
        p=read(e/'核验'/(slug(s['prior'])+'_interval.json'))
        must(p['program']==s['program']and p['code']==s['methods'],'same time build')
    return dict(LAB_PHASE_SETTING=r['variant'],LAB_PHASE_KEYS=str(tape),LAB_PHASE_RECORD='active',LAB_TRANSITION_READS='audit')

def clock_records(raw,served,frame,n,logical):
    must(len(raw)==len(served),'read coverage')
    changed=0
    for (a,i,x),(b,j,y)in zip(raw,served):
        must((a,i)==(b,j)and math.isfinite(y) and y>=0,'same call')
        expected=float(np.float32(1/60))if logical and 0<=a-frame<n and i<2 else x
        must(y==expected,'unexpected timer scope')
        changed+=int(y!=x)
    return changed
def random_boundaries(blob,m):
    dtype=[('frame','<i4'),('tick','<i4'),('side','<i4'),('state','<i8',4)]
    raw=np.frombuffer(blob,dtype=dtype).reshape(-1,2)
    must(len(raw)==len(m['tick'])and np.all(raw['side']==[0,1])and
        np.all(raw['tick']==m['tick'][:,None])and np.array_equal(raw['frame'][:,0],m['unity'])and
        np.array_equal(raw['frame'][:,1],m['unityAfter']),'random marker')
    return raw['state']
def rng_changes(left,right):
    n=min(len(left),len(right));different=np.any(left[:n]!=right[:n],axis=2)
    def summarize(mask):
        ids=np.flatnonzero(mask)
        return dict(changes=len(ids),first=int(ids[0])if len(ids)else None)
    return dict(pre=summarize(different[:,0]),post=summarize(different[:,1]))

def measure(v,f,actor,q):
    m,h,w,labels=actor;t=v['variant'];n=len(m['tick'])
    random_file=f/'phase-random.bin';rng=random_boundaries(random_file.read_bytes(),m)
    native=f/'transition-reads.bin';served=f/'phase-served.bin';signals=f/'phase-inputs.bin'
    raw=records(native.read_bytes());sent=list(struct.iter_unpack('<2if',served.read_bytes()))
    observers=clock_records(raw,sent,int(m['unity'][0]),n,t=='logical')
    keys=np.fromfile(signals,dtype=[('frame','<i4'),('t','<i4'),('plan','<i4'),('mask','<i4'),('at','<i8')])
    source=envroot('SKUL_EVIDENCE')/'实验'/(q['tag']+'_sequence')/'buttons.bin'
    expected=np.fromfile(source,dtype='<i4')[:n]
    must(len(keys)==n and np.array_equal(keys['frame'],m['unity']) and np.array_equal(keys['t'],m['tick'])
        and all(np.array_equal(y,expected)for y in (m['requested'],m['held'],keys['mask']))
        and np.all(np.diff(keys['at'])>0),'body')
    wall=np.r_[m['before'],m['end'][-1]]/h
    gaps=np.diff(keys['at'])/h
    if t=='reference':must(np.all(gaps>=1/60-1.e-6),'actual schedule')
    real=summarize(raw,int(m['unity'][0]),wall,m['globalDt']==0)
    applied=summarize(sent,int(m['unity'][0]),wall,m['globalDt']==0)
    transitions=[]
    for tick in np.flatnonzero(m['roomAfter']!=m['room']).tolist():
        transitions.append(dict(tick=tick,before=int(m['room'][tick]),after=int(m['roomAfter'][tick]),
           seconds=float(m['end'][tick]/h),physics=int(m['fixedAfter'][tick]-m['fixed'][0]),time=float(m['time'][tick]-m['time'][0])))
    outcome=read(f/'e000/result.json')['endpoint']
    print(v['label'],t,n,round(float(wall[-1]),3),int(applied['paused']),int(m['fixedAfter'][-1]-m['fixed'][0]),
          [(c['tick'],round(c['seconds'],3))for c in transitions],[(x['kind'],x['frames'])for x in applied['spans'][:6]])
    return dict(original=real,used=applied,changed=observers,crossings=transitions,seconds=float(wall[-1]),
        boundary_gaps=int(np.sum(np.any(rng[1:,0]!=rng[:-1,1],axis=1))),
        proposed_diff=int(np.count_nonzero(keys['plan']!=expected)),physics=int(m['fixedAfter'][-1]-m['fixed'][0]),
        game=float(m['globalDt'].sum()),start=int(m['room'][0]),gaps_ms=[float(k)for k in np.quantile(gaps,[0,.5,.95,.99,1])*1000],
        over_20ms=int(np.count_nonzero(gaps>.020)),hashes={p.name:sha(p)for p in (native,served,signals,random_file,f/'actor.f64',f/'actor.labels')},
        terminal={key:x for key,x in outcome.items()if key not in ('seed','playSeconds')},
        entered=[labels[int(i)]for i in np.unique(m['map'])])

def conclude(e,q,rows):
    from actor_review import load_actor
    from actor_pairs import compare
    from itertools import combinations
    parent=[]
    if q['prior']:parent=read(e/'核验'/(q['prior']+'_interval.json'))['rows']
    samples=parent+rows;series={};states={}
    for r in samples:
        slot=e/'实验'/r['label']/'slot01'
        must(all(sha(slot/f)==z for f,z in r['data']['hashes'].items()),'frozen component')
        series[r['label']]=load_actor(slot)
        states[r['label']]=random_boundaries((slot/'phase-random.bin').read_bytes(),series[r['label']][0])
    contrasts=[]
    for a,b in combinations(samples,2):
        if parent and a in parent and b in parent:continue
        i,j=a['label'],b['label'];pre=a['data'];post=b['data']
        facts=compare(series[i],series[j]);delta=rng_changes(states[i],states[j])
        same=pre['terminal'].keys()==post['terminal'].keys()
        changes=[k for k,v in pre['terminal'].items()if post['terminal'].get(k)!=v]
        contrasts.append(dict(left=i,right=j,arms=[a['arm'],b['arm']],same_keys=same,endpoint_differences=changes,core=facts,
             random=delta,joint=not changes and same and not facts['core']['changes']and not any(y['changes']for y in delta.values())))
        print(i,j,facts['common_prefix'],facts['groups']['input']['changes'],changes[:6])
    eligible=not parent and all(t['measurement']['frames']==N for t in rows)and all(
        all(any(x['kind']==z and x['complete'] for x in t['data']['used']['spans'])for z in (0,1))
        for t in rows if t['arm']=='reference')and all(not a['core']['groups']['input']['changes']for a in contrasts)
    return dict(extend=eligible,comparisons=contrasts,
       scope='Observed fixed masks, scaled and unscaled intervals and relative physics only. Unity random state sampled at control boundaries, not every internal source. The game may produce different outcomes from one input stream. These are not closed-loop results.')
