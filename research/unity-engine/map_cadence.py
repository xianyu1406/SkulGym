"""Observe native resource readiness and test a selective wait in a private worker."""
import numpy as np
import itertools
import struct
from engine_run import *
from build_probe import replace,before,after
from phase_components import edit as components, deploy as stage_axes,check_readback,CLOCK_SITES
import interval_trial as simple
from interval_trial import N

FILES=(*simple.FILES,'phase_components.py','map_cadence.py')
TARGETS=simple.TARGETS
ENVIRONMENT=(*simple.ENVIRONMENT,'LAB_MAP_CADENCE')
def deploy(name):
    stage_axes(name);p=envroot('SKUL_EVIDENCE')/'work'/slug(name)
    f=p/'player_overlay.py';origin=sha(f)
    s=before(f.read_text('utf8'),"    elif mode=='motor':",
        "    elif mode=='mapwait':\n        import map_cadence as impl\n")
    f.write_text(s,encoding='utf8',newline='\n')
    save(p/'map-source.json',dict(origin=origin,version=sha(f),method=sha(Path(__file__))))
def edit(src):
    out=components(src)
    a=out['AgentLink.cs'].decode('utf8')
    a=before(a,'        static void Decide(){','''        static bool MissingScene(){
            var current=Level;
            return current==null||current.currentChapter==null||current.currentChapter.map==null;
        }
''')
    a=replace(a,'IntervalSource.Enter(episodeFrame);','IntervalSource.Enter(episodeFrame,MissingScene(),pendingLoads>0);')
    out['AgentLink.cs']=a.encode('utf8')
    c=out['IntervalSource.cs'].decode('utf8')
    c=before(c,'        internal static void Enter(int tick) {','''        static bool gated;
        static BinaryWriter receipts;
''')
    c=replace(c,'internal static void Enter(int tick) {','internal static void Enter(int tick,bool missing,bool loading) {')
    c=after(c,'origin=Time.frameCount;','''
                string phase=Environment.GetEnvironmentVariable("LAB_MAP_CADENCE");
                gated=phase=="limit";
                if(!gated&&phase!="watch")throw new InvalidOperationException("Pacing observation mode");
                receipts=new BinaryWriter(new FileStream(Path.Combine(root,"resource-clock.bin"),FileMode.CreateNew,FileAccess.Write,FileShare.Read,65536));''')
    c=replace(c,'if(paced&&tick>0){','''long before=now;
            bool limit=paced||(gated&&missing);
            if(limit&&tick>0){''')
    c=before(c,'            ready=now;Marker(tick,0);','''            int flags=(Time.timeScale==0f?1:0)|(loading?2:0)|(missing?4:0)|(limit?8:0);
            receipts.Write(tick);receipts.Write(Time.frameCount);receipts.Write(flags);
            receipts.Write(before);receipts.Write(now);
''')
    c=after(c,'log.Dispose();deliveries.Dispose();rng.Dispose();','receipts.Dispose();receipts=null;')
    out['IntervalSource.cs']=c.encode('utf8')
    return out

def admissible(watch,trial):
    must(watch['technical'] and watch['extend'] and trial['technical'] and trial['summary']['complete']
        and watch['program']==trial['program'] and watch['code']==trial['code'],'same clock implementation')
    ref=[q['after_fade']for q in watch['summary']['observations']if q['arm']=='reference']
    active=[q for q in trial['summary']['observations']if q['arm']=='both']
    must(len(ref)==len(active)==2 and None not in ref and all(q['after_fade']is not None and
      q['after_fade']>max(60,*ref)and q['camera']and q['fade_in'] and q['fade_out']for q in active),'no remaining exposure')
def inputs(e,tag,stage,prior,write):
    must(stage=='fixed'and prior,'scope')
    f=e/'核验'/(slug(prior)+'_components.json')
    fact=read(f);p=read(e/'work'/(prior+'.json'));label=p['prior']
    g=e/'核验'/(slug(label)+'_components.json');ctl=read(g)
    must(sha(g)==p['parameters']['verified']and fact['source']==sha(e/'work'/(prior+'.json')),'parent')
    admissible(ctl,fact)
    source=e/'实验'/(prior+'_sequence/buttons.bin')
    target=e/'实验'/(slug(tag)+'_sequence/buttons.bin')
    must(sha(source)==p['parameters']['stream'] and source.stat().st_size==N*4,'prefix')
    if write:
        target.parent.mkdir()
        with target.open('xb')as h:h.write(source.read_bytes())
    local=read(here/'map-source.json')
    must(local['version']==sha(here/'player_overlay.py')and local['method']==sha(Path(__file__))and
          sha(source)==sha(target),'staged input')
    rounds=['reference','both','map']
    return [('castle',N,i) for i in rounds+rounds[::-1]],dict(stream=sha(target),factor=sha(f),control=sha(g),
        stage=sha(here/'map-source.json'))
def switches(s,r,e):
    tape=e/'实验'/(slug(s['tag'])+'_sequence')/'buttons.bin';arm=r['variant']
    must(arm in ('reference','both','map') and sha(tape)==s['parameters']['stream'],'prefix')
    return dict(LAB_PHASE_SETTING='reference'if arm=='reference'else'both',LAB_PHASE_KEYS=str(tape),
        LAB_PHASE_RECORD='active',LAB_TRANSITION_READS='audit',LAB_MAP_CADENCE='limit'if arm=='map'else'watch')
def segments(mask):
    edges=np.diff(np.r_[False,mask,False].astype('i1'))
    return [[int(x),int(y)]for x,y in zip(np.flatnonzero(edges==1),np.flatnonzero(edges==-1))]
def check_receipts(payload,stream,m,hz,arm):
    a=np.frombuffer(payload,dtype=[('tick','i4'),('frame','i4'),('flags','i4'),('pre','i8'),('post','i8')])
    b=np.frombuffer(stream,dtype=[('frame','i4'),('tick','i4'),('plan','i4'),('mask','i4'),('ready','i8')])
    must(len(a)==len(b)==len(m['tick']) and np.array_equal(a['tick'],m['tick'])and
       np.array_equal(a['frame'],m['unity'])and np.array_equal(a['post'],b['ready'])and
       np.all((a['flags']>=0)&(a['flags']<16))and np.all(a['pre']<=a['post']),'aligned')
    masks={k:(a['flags']&(1<<i))!=0 for i,k in enumerate(('stopped','loading','missing','limit'))}
    expected={'reference':np.ones(len(a),dtype=bool),'both':np.zeros(len(a),dtype=bool),'map':masks['missing']}[arm]
    must(np.array_equal(expected,masks['limit'])and np.all(a['post'][~expected]==a['pre'][~expected])and
         np.all(np.diff(a['post'])[expected[1:]]/hz>=1/60-1.e-6),'limits')
    wait=a['post']-a['pre'];paid=wait>0
    return dict(counts={k:int(v.sum())for k,v in masks.items()},runs={k:segments(v)for k,v in masks.items()},
           paid=int(paid.sum()),elapsed=float(wait.sum()/hz),outside=int(np.sum(paid&~masks['missing'])),
           already_late=int((expected[1:]&~paid[1:]).sum()))

def measure(v,f,actor,q):
    arm=v['variant'];m,hz,_,_=actor;proof=f/'clock-sites.txt'
    must(tuple(map(int,proof.read_text('utf-8-sig').split(',')))==CLOCK_SITES,'readback counters')
    def check(a,b,c,d,_):return check_readback(a,b,c,d,'reference'if arm=='reference'else'both')
    z=simple.measure(v,f,actor,q,check_clock=check)
    p=f/'resource-clock.bin'
    service=check_receipts(p.read_bytes(),(f/'phase-inputs.bin').read_bytes(),m,hz,arm)
    moved=np.flatnonzero(np.hypot(m['x']-m['x'][0],m['y']-m['y'][0])>.001)
    jumps=np.flatnonzero(np.hypot(np.diff(m['x']),np.diff(m['y']))>3)+1
    z['hashes'].update({p.name:sha(p),proof.name:sha(proof)})
    return dict(z,resources=service,first_movement=int(moved[0])if len(moved)else None,
                large_displacement=jumps.tolist())
def conclude(e,q,rows):
    from actor_pairs import compare
    from actor_review import load_actor
    from phase_components import timing
    trace=[timing(s)for s in rows];cohorts={};series={};states={}
    for t,r in zip(trace,rows):
        k=r['label'];f=e/'实验'/k/'slot01';a=r['data'];p=a['resources']
        series[k]=load_actor(f);states[k]=simple.random_boundaries((f/'phase-random.bin').read_bytes(),series[k][0])
        overlap=0
        if t['after_fade'] is not None:
            first=t['first']+t['fade_out'];end=first+t['after_fade']
            overlap=sum(max(0,min(end,b)-max(first,a))for a,b in p['runs']['missing'])
        cohort=dict(t,missing=p['counts']['missing'],matching=overlap,paid=p['paid'],wait=p['elapsed'],
                    first_movement=a['first_movement'],shifts=a['large_displacement'])
        cohorts.setdefault(r['arm'],[]).append(cohort)
        print(k,t['after_fade'],cohort['missing'],overlap,round(cohort['wait'],3),t['crossing'])
    pairs=[]
    for a,b in itertools.combinations(rows,2):
        i=a['label'];j=b['label'];x=a['data']['terminal'];y=b['data']['terminal']
        c=compare(series[i],series[j]);rng=simple.rng_changes(states[i],states[j])
        outcomes=[key for key in sorted(set(x)|set(y))if x.get(key)!=y.get(key)]
        pairs.append(dict(a=i,b=j,arms=[a['arm'],b['arm']],states=c,rng=rng,outcome=outcomes))
    must(all(not v['states']['groups']['input']['changes']for v in pairs),'applied commands')
    return dict(extend=False,comparisons=pairs,cohorts=cohorts,
                scope='Only the map-absence condition can trigger selective wall pacing. Long trajectory fidelity remains unproven.')
if __name__=='__main__':
    if sys.argv[1]=='deploy':deploy(sys.argv[2])
    else:raise SystemExit('Use player_overlay in a sealed private working copy.')
