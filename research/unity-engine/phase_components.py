"""Separately test camera and general fade timing with identical real updates.

Only derived, finite research copies receive these changes. No writes to an
existing worker, original Unity assembly, system timer or trained model.
"""
from engine_run import *
from build_probe import replace,before
import interval_trial as simple
from interval_trial import N
import numpy as np

FILES=(*simple.FILES,'phase_components.py')
ENVIRONMENT=simple.ENVIRONMENT
TARGETS=simple.TARGETS
CLOCK_SITES=(1,1,2,1,1,1,1,1)
DOMAINS={'reference':(), 'original':(), 'logical':(0,1), 'camera':(2,3), 'both':(0,1,2,3)}

def deploy(name):
    import player_overlay as bridge
    bridge.deploy(name)
    e=envroot('SKUL_EVIDENCE');root=e/'work'/name
    originals=read(root/'source.json')['reference'];edits={}
    # Keep the original launcher's complete integrity contract and only add
    # an observer type and a readback checker argument in the private copy.
    for k in ('interval_trial.py','player_overlay.py','transition_intervals.py'):
        f=root/k;must(sha(f)==originals[k],'clean input');s=f.read_text('utf8')
        if k=='interval_trial.py':
            s=replace(s,'def measure(v,f,actor,q):','def measure(v,f,actor,q,check_clock=clock_records):')
            s=replace(s,"observers=clock_records(raw,sent,int(m['unity'][0]),n,t=='logical')",
                         "observers=check_clock(raw,sent,int(m['unity'][0]),n,t=='logical')")
        elif k=='transition_intervals.py':
            s=replace(s,"struct.unpack_from('<8i',data)==(1,)*8","struct.unpack_from('<8i',data)=="+repr(CLOCK_SITES))
        else:s=before(s,"    elif mode=='motor':","    elif mode=='components':\n        import phase_components as impl\n")
        f.write_text(s,encoding='utf8',newline='\n');edits[k]=sha(f)
    save(root/'timing-source.json',dict(originals={k:originals[k]for k in edits},edits=edits,agent=sha(here/'phase_components.py')))
    print('CLOCK DOMAIN ADAPTER',edits)

def edit(src):
    out=simple.edit(src)
    s=out['TransitionReads.cs'].decode('utf8')
    s=replace(s,'Services.FadeInOut+<CCustomFadeOut>d__16','CastleCameraController+<CTransitionToInside>d__18')
    s=replace(s,'Services.FadeInOut+<CCustomFadeIn>d__17','CastleCameraController+<CTransitionToOutside>d__19')
    # Eight functions, nine call sites. Keep actual counts in the file header.
    s=replace(s,'if(Array.Exists(coverage,v=>v!=1))throw new InvalidOperationException("Changed clock readers");',
        '''int[] expected={'''+','.join(map(str,CLOCK_SITES))+'''};
            File.WriteAllText(Path.Combine(Environment.GetEnvironmentVariable("PILOT_LOG"),"clock-sites.txt"),
                String.Join(",",Array.ConvertAll(coverage,n=>n.ToString())));
            for(int j=0;j<expected.Length;j++)if(coverage[j]!=expected[j])
                throw new InvalidOperationException("Unsupported clock method "+j+" calls "+coverage[j]);''')
    out['TransitionReads.cs']=s.encode('utf8')
    s=out['IntervalSource.cs'].decode('utf8')
    s=replace(s,'static bool simulated,paced;','static bool simulated,paced,camera;')
    s=replace(s,'simulated=name=="logical";','simulated=name=="logical"||name=="both";camera=name=="camera"||name=="both";')
    s=replace(s,'!paced&&!simulated&&name!="original"','!paced&&!simulated&&!camera&&name!="original"')
    s=replace(s,'simulated&&offset>=0&&offset<masks.Length&&kind<2&&!Time.inFixedTimeStep',
                'offset>=0&&offset<masks.Length&&((simulated&&kind<2)||(camera&&kind>=2&&kind<4))&&!Time.inFixedTimeStep')
    out['IntervalSource.cs']=s.encode('utf8')
    return out

def service_start(r):
    return next((s['first']for s in r['data']['used']['spans']if s['kind']==1),None)
def early(arms):
    orig=[service_start(q)for q in arms if q['arm']=='original']
    reference=[service_start(q)for q in arms if q['arm']=='reference']
    return bool(len(orig)==len(reference)==2 and None not in orig+reference and min(orig)>max(reference)+30)
def settings(verification):
    if verification:return ['reference','original','original','reference']
    basis=['original','logical','camera','both']
    return basis+basis[::-1]
def inputs(e,tag,stage,prior,write):
    must(stage in ('watch','factor') and (stage=='factor')==bool(prior),'phase')
    transform=read(here/'timing-source.json')
    must(all(sha(here/k)==v for k,v in transform['edits'].items())and sha(Path(__file__))==transform['agent'],'adapter')
    a=e/'核验/paced_open27_interval.json';b=e/'核验/logical_open27_interval.json'
    x=read(a);y=read(b)
    must(x['technical']and x['extend']and early(x['rows']) and y['technical']and
       x['program']==y['program']and len(y['rows'])==2 and all(r['data']['changed']>0 and
       r['measurement']['frames']==N for r in y['rows']),'timing gap')
    origin=e/'实验/paced_open27_sequence/buttons.bin'
    must(sha(origin)==read(e/'work/paced_open27.json')['parameters']['stream']and origin.stat().st_size==N*4,'same prefix')
    ref=None
    if prior:
        f=e/'核验'/(slug(prior)+'_components.json');p=read(f)
        must(p['technical']and p['extend']and p['stage']=='watch','calibration')
        ref=sha(f)
    dest=e/'实验'/(slug(tag)+'_sequence')/'buttons.bin'
    if write:
        dest.parent.mkdir()
        with dest.open('xb')as w:w.write(origin.read_bytes())
    must(sha(dest)==sha(origin),'fixed stream')
    failure=e/'核验/axis_start27_stop.json';old=read(failure)
    must(old['controls']==0 and old['safety']['save_unchanged']and old['exit']['removed'],'prior failure')
    return [('castle',N,k)for k in settings(stage=='watch')],dict(original=sha(a),proof=sha(b),stream=sha(dest),failure=sha(failure),
          verified=ref,adapted=sha(here/'timing-source.json'))

def switches(s,r,e):
    tape=e/'实验'/(slug(s['tag'])+'_sequence')/'buttons.bin'
    must(sha(tape)==s['parameters']['stream']and r['variant']in DOMAINS,'domain')
    if s['prior']:
        p=read(e/'核验'/(slug(s['prior'])+'_components.json'))
        must(p['program']==s['program']and p['code']==s['methods'],'unchanged')
    return dict(LAB_PHASE_SETTING=r['variant'],LAB_PHASE_KEYS=str(tape),LAB_PHASE_RECORD='active',LAB_TRANSITION_READS='audit')
def check_readback(raw,sent,frame,n,arm):
    must(len(raw)==len(sent),'same count')
    count=0
    for (a,k,u),(b,j,v)in zip(raw,sent):
        must(a==b and k==j and 0<=k<8,'same call')
        expected=float(np.float32(1/60)) if 0<=a-frame<n and k in DOMAINS[arm] else u
        must(v==expected,'scope')
        count+=int(v!=u)
    return count
def measure(v,f,actor,q):
    def verify(a,b,c,d,_):return check_readback(a,b,c,d,v['variant'])
    proof=f/'clock-sites.txt'
    values=tuple(map(int,proof.read_text('utf-8-sig').split(',')))
    must(values==CLOCK_SITES,'reader coverage')
    return dict(simple.measure(v,f,actor,q,check_clock=verify),sites=list(values),initialization=sha(proof))

def timing(r):
    x=r['data'];u=x['used'];first=service_start(r)
    def initial(k):
        return next((v for v in sorted(u['spans'],key=lambda x:x['first'])if v['kind']==k),None)
    a,b,c=initial(1),initial(0),initial(3)
    move=x['crossings'][0]if x['crossings']else {}
    return dict(arm=r['arm'],label=r['label'],first=first,
        fade_out=a['frames']if a else None,fade_in=b['frames']if b else None,
        after_fade=(b['first']-a['last']-1)if a and b and a['last']<b['first']else None,
        camera_initial=c['first']if c else None,camera=c['frames']if c else None,
        crossing=move.get('tick'),wall=move.get('seconds'),
        paused=u['paused'],controls=r['measurement']['frames'],fixed=x['physics'],seconds=x['seconds'])

def contrasts(rows):
    fields=('first','fade_out','fade_in','after_fade','camera','crossing','wall','paused','fixed','seconds')
    summary={}
    for key in fields:
        means={}
        for arm in settings(False)[:4]:
            a=[t[key]for t in rows if t['arm']==arm]
            means[arm]=None if len(a)!=2 or any(v is None for v in a)else sum(a)/2
        terms=None
        if None not in means.values():
            o=means['original'];s=means['logical'];c=means['camera'];b=means['both']
            terms=dict(camera_without_service=c-o,service_without_camera=s-o,combined=b-o,
                 interaction=b-c-s+o,camera_main=((b-s)+(c-o))/2,service_main=((b-c)+(s-o))/2)
        summary[key]=dict(means=means,effects=terms)
    return summary

def conclude(e,q,rows):
    from actor_pairs import compare
    from actor_review import load_actor
    from itertools import combinations
    parent=[]
    if q['prior']:parent=read(e/'核验'/(q['prior']+'_components.json'))['rows']
    observed=parent+rows;comparisons=[];actors={};rng={}
    for r in observed:
        f=e/'实验'/r['label']/'slot01'
        must(all(sha(f/key)==val for key,val in r['data']['hashes'].items()),'integrity')
        actors[r['label']]=load_actor(f)
        rng[r['label']]=simple.random_boundaries((f/'phase-random.bin').read_bytes(),actors[r['label']][0])
    for x,y in combinations(observed,2):
        i,j=x['label'],y['label'];a,b=x['data'],y['data']
        pair=compare(actors[i],actors[j]);delta=simple.rng_changes(rng[i],rng[j])
        outcome=[k for k in sorted(set(a['terminal'])|set(b['terminal'])) if a['terminal'].get(k)!=b['terminal'].get(k)]
        comparisons.append(dict(a=i,b=j,arms=[x['arm'],y['arm']],states=pair,rng=delta,outcome=outcome))
    trace=[timing(r)for r in rows]
    good=all(z['measurement']['frames']==N and not z['data']['boundary_gaps']for z in observed)and all(
        not v['states']['groups']['input']['changes']for v in comparisons)
    allow=good and q['stage']=='watch'and early(rows) and all(t['camera']and t['camera_initial']<=t['first']
        and t['fade_out'] and t['fade_in'] for t in trace)
    for s in trace:print(s['arm'],s['camera_initial'],s['camera'],s['first'],s['fade_out'],s['after_fade'],s['fade_in'],s['crossing'])
    return dict(extend=bool(allow),complete=good,observations=trace,
      effects=contrasts(trace)if q['stage']=='factor'else None,comparisons=comparisons,
      scope='Two control streams are repetitions of one fixed prefix. Independent processes, no random reset. No training certificate.')
if __name__=='__main__':
    if sys.argv[1]=='deploy':deploy(sys.argv[2])
    else:raise SystemExit('deploy a private study copy')
