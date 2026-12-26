"""Observe whether interval forecasts have an opportunity to change an action."""
from engine_run import *
from impact_observer import audit as controller,signature
from actor_study import open_study,binding
from actor_review import load_actor,audit
from actor_pairs import compare
from actor_group_audit import events
from actor_query_trial import inspect as lookup
from action_windows import opportunity,evaluate
from contact_signal import parse,summarize
import gzip,numpy as np

PARTS={'reference':[('tree',6000),('hero',12000)],
       'transfer':[('chimera',18000),('twins',18000),('late',18000),('plain',24000),('combat',24000),('m0',48000)]}
FIELDS='tick unity action flags hp shield taken damage dashCd footX footY recurrence rhythmRisk risk9 expectedStrike avoidableExposure'.split()
def inputs():
    e=envroot('SKUL_EVIDENCE')
    p=next((e.parent/'小骨实战/原版加速与自主玩家26').glob('22-*.md'))
    return dict(pre=sha(p),methods=signature(),initial=sha(e/'核验/lookup_speed27_queries.json'),
          scope=sha(e/'核验/rhythms_discovery27.json'),future=sha(e/'核验/rhythms_prospective27.json'))
def make(tag,build,group,until,prior=None):
    root,meta=controller(build);e=envroot('SKUL_EVIDENCE');roster=read(e/'基准/design02.json')['cases']
    must(group in PARTS and time.time()<until<=time.time()+86400,'phase')
    if group=='transfer':
        proof=e/'核验'/(slug(prior)+'_timing.json');v=read(proof)
        must(v['phase']=='reference'and v['accepted']and v['program']==meta['dll']and v['evidence']==inputs(),'same observer')
    else:must(not prior,'separate')
    rows=[dict(label=slug(f'{tag}_{i:02d}'),case=c,frames=n,workers=1,batch=360,initial=roster[c],lookup='guarded')for i,(c,n)in enumerate(PARTS[group])]
    must(not any((e/'实验'/r['label']).exists()for r in rows),'new study')
    save(e/'work'/(slug(tag)+'.json'),dict(at=stamp(),until=until,scope='contact availability',role=group,program=meta['dll'],
         build=build,player=meta['player'],material=sha(root/'manifest.json'),controller=sha(e/'基准/controller.json'),
         design=sha(e/'基准/design02.json'),code=binding(),inspector=inputs(),allocation=rows,guard=dataclasses.asdict(Guard()),
         previous=sha(proof)if prior else None,reason='No action proposals. Compare exact short player behavior, then count the time windows, uncertainty and actual positive contacts on bounded engineering starts.'))
    print('PLANNED',tag,len(rows),sum(q['frames']for q in rows))
def capture(path,series):
    groups=[];prev=None;ids={};matched=ambiguous=0;checks=0
    with gzip.open(path/'states.jsonl.gz','rb')as f:
        for raw in f:
            s=json.loads(raw);t=s['frame']
            must(t<len(series['tick']) and abs(series['taken'][t]-s['taken'])<.001 and abs(series['hp'][t]-s['hp'])<.001,'meter alignment')
            boundary=prev is None or prev['room']!=s['room']or prev['map']!=s['map']or t-prev['frame']>60
            if boundary:groups.append(dict(limit=t,events=[]));ids={}
            g=groups[-1];g['limit']=t;checks+=1
            change=0 if prev is None else s['taken']-prev['taken'];prev=s
            if not s.get('hits'):continue
            tags=parse(s['hits'])
            if boundary or tags is None or change<0 or abs(change-sum(tags.values()))>.0500001:
                ambiguous+=1;continue
            matched+=1
            for ident,amount in tags.items():g['events'].append([t,ids.setdefault(ident,len(ids)),s['footX'],s['footY'],round(amount,4)])
    return [x for x in groups if x['events']],dict(matched=matched,unmatched=ambiguous,sampled=checks)
def reduce(path,meter):
    f=path/'options.bin'
    values=np.fromfile(f,dtype=np.dtype([(k,'<i4'if n<4 else'<f4')for n,k in enumerate(FIELDS)]))
    n=len(values);must(n==len(meter['tick'])and f.stat().st_size==64*n,'one record per control')
    must(all(np.all(np.isfinite(values[k]))for k in FIELDS),'floats')
    flags=values['flags'];keys=values['action']
    must(np.all(flags>=0)and np.all(flags<65536)and np.array_equal(keys,meter['requested']),'chords')
    for k in ('tick','unity','hp','shield','taken','damage','dashCd','footX','footY','risk9','expectedStrike'):
        must(np.array_equal(values[k],meter[k]),'current state '+k)
    for bit,name in [(2,'hasDash'),(4,'invulnerable'),(64,'blocked'),(128,'dialogue'),(2048,'interacting'),(32768,'hasInvulnerability')]:
        must(np.array_equal((flags&bit)!=0,meter[name]!=0),'status '+name)
    complete=(keys==meter['held'])&(meter['sampled']==262143)&(meter['bind']==meter['unity'])
    def state(t):return dict(flags=int(flags[t]),key=int(keys[t]),complete=bool(complete[t]),live=bool(meter['scale'][t]>0),shield=float(values['shield'][t]))
    parts,joined=capture(path,meter);clock=summarize(parts)['90']
    result=opportunity(parts,state)
    dash=(meter['pressed'][:-1].astype('i4')&32)!=0
    eligible=((flags[:-1]&3)==3)&(meter['scale'][:-1]>0)&complete[:-1]
    fresh=((flags[:-1]&8)==0)&((flags[1:]&8)!=0)
    return dict(id=sha(f),results=result,controls=n,estimated_events=clock['events'],amount=clock['damage'],
       verified=bool(np.all(complete)),joined=joined,observed_active=int(eligible.sum()),
       presses_with_response=int((dash&fresh&eligible).sum()),presses_with_next=int(dash.sum()),
       presses_available=int((dash&eligible).sum()),last_without_next=bool(meter['pressed'][-1].astype('i4')&32))
def detail(tag,i,store=False):
    d,e,p,s,r,book=open_study(tag,i);k=r['label'];folder=e/'实验'/k/'slot01'
    task=read(book/(k+'.verified.json'));obs=load_actor(folder)
    must(s['inspector']==inputs()and task['workers']==1 and task['case']==r['case']and
         s['program']==read(folder/'actor-config.json')['application'],'calibration')
    q=reduce(folder,obs[0]);ref=None
    if s['role']=='reference':
        earlier=read(e/'核验/lookup_speed27_queries.json')
        source=next(t for t in earlier['rows']if t['case']==r['case']and t['checks']['method']=='guarded')
        source_file=e/'work/lookup_speed27-receipts'/(source['label']+'.verified.json')
        base=e/'实验'/source['label']/'slot01'
        must(source['evidence']==sha(source_file)and all(sha(base/j)==v for j,v in read(source_file)['measurement'].items()),'reference')
        shared=compare(load_actor(base),obs)
        ref=(not shared['core']['changes']and shared['through']==r['frames']==task['actual']and
             sha(base/'actions.bin')==sha(folder/'actions.bin')and events(base/'states.jsonl.gz')==events(folder/'states.jsonl.gz'))
    query=lookup(folder,'guarded',True)
    q.update(case=r['case'],receipt=sha(book/(k+'.verified.json')),query=query,aligned=ref,
       accepted=task['accepted']and q['verified']and query['correct']and ref is not False,
       observed=task['actual'],status=task['terminal'],wall=task['inclusive'],cpu=task['cpu_s'],memory=task['safety']['peak_private'])
    if store:
        save(book/(k+'.windows.json'),q)
        print('CHECKED',q['accepted'],q['controls'],q['estimated_events'],q['results']['counts'],flush=True)
        must(q['accepted'],'check failed')
    return q
def report(tag):
    d,e,p,s,_,book=open_study(tag,0);rows=[]
    for i,x in enumerate(s['allocation']):
        must(read(book/(x['label']+'.verified.json'))==audit(tag,i),'dispatch')
        row=detail(tag,i)
        must(row==read(book/(x['label']+'.windows.json')),'observation')
        rows.append(row)
    v=dict(schema='timing-action-opportunity/v1',protocol=sha(p),phase=s['role'],program=s['program'],evidence=inputs(),
       samples=rows,accepted=all(r['accepted']for r in rows),scope='Observer only. Forecast outcomes use later labels. Loaded weapons and i-frames determine sampled readiness. Availability is necessary for the modeled dash, never sufficient to evade or sustain output.')
    v['totals']=evaluate(v)
    save(e/'核验'/(tag+'_timing.json'),v)
    print('REVIEWED',len(rows),v['totals'])
if __name__=='__main__':
    if sys.argv[1]=='plan':make(*sys.argv[2:5],float(sys.argv[5]),*sys.argv[6:])
    else:report(sys.argv[1])
