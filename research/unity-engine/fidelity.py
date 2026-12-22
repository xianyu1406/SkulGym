"""Fidelity on time-indexed closed episodes. Reject comparisons with unmatched input prefixes.
A sensor projection, even at full resolution, never proves equality of hidden engine memory.
"""
from __future__ import annotations
import itertools,math,json,statistics,hashlib
from collections import Counter
from evidence import *
FIELDS={
 'controls':'held pressed released sampled',
 'player':'x y footX footY vx vy facing grounded wallLeft wallRight ceiling bodyHeight halfWidth airJumpCount movement actionType runningTypes motion motionTime transformed',
 'combat':'hp maxHp shield taken damage healing kills bossKills revives hasInvulnerability hasEvasion invulnerability evasion',
 'resources':'skill1Ready skill2Ready skill1Cd skill2Cd dashReady dashCd swapReady swapCd basicReady essenceCd hasEssence',
 'opponents':'enemyCount enemyNames enemyBodies enemyMotionClips enemyMotions enemies enemyBoxes enemyTiming enemyShields enemyAction enemyClockState',
 'collisions':'projectileCount projectiles orbSizes sweeps sweepAxes triggers triggerAxes hazards warningLabels hitboxes hitboxLabels threatFrom activeThroughput',
 'inventory':'items slots skull nextSkull gold quartz darkQuartz bones upgrades inscriptions essence unlocked rank skills skill1 skill2 otherSkills',
 'offers':'objects objectNames objectCount interactionModes stock currency prices pressHints pressKeys canSalvage discardQuote mapKinds',
 'world':'room stage map path chapter node stages paths exitTypes route tiles segments bounds jumps springs spike pads cleared claimableReward',
 'events':'hits deaths freedHere dialogue blocked rescueNearby rescued castleServices hiddenDoor clues emperorCleared outcome stop resultSource',
 'settings':'difficulty rookie tech traits seed',
 'time':'dt unityDt actorDt',
 'runtime_ids':'objectIds breakableIds playerId moveId enemyIds wardIds projectileIds mechanismIds barrierId interacting',
 'absolute_clocks':'unityFrame bindFrame inputWait'}
def field_group():
    groups={}
    for k,v in FIELDS.items():
        for term in v.split():
            must(term not in groups,'overlapping labels')
            groups[term]=k
    return groups
def frame_stream(trace):
    f=trace.witness
    entry=read(trace.folder/'entry.json')
    if f.name=='per_step.jsonl':yield entry
    if not f.exists():raise ValueError('no full frame witness')
    yield from readrows(f)
    if f.name!='per_step.jsonl':yield trace.latest
def same_value(a,b,tolerance=1e-5):
    # Exact categorical values. An optional numeric tolerance is a sensitivity check only.
    if type(a)!=type(b):return False
    if isinstance(a,list):return len(a)==len(b)and all(same_value(x,y,tolerance)for x,y in zip(a,b))
    if isinstance(a,float):return math.isfinite(a)and math.isfinite(b)and abs(a-b)<=tolerance
    return a==b
def pair_json(x,y):
    must(x.spec['case']==y.spec['case'],'unmatched case')
    fg=field_group()
    cnt=Counter();exact=Counter();approx=Counter();first={};first_domain={};keys=None;common=0
    fixed=0;allfields=0;maxerr={}
    initial=None
    for t,(a,b)in enumerate(itertools.zip_longest(frame_stream(x),frame_stream(y))):
        if a is None or b is None:continue
        must(a['frame']==b['frame']==t,'signal offset')
        if keys is None:
            keys=set(a.keys())
            initial=(a['unityFrame'],b['unityFrame'])
        must(set(a)==set(b)==keys,'schema variation')
        change=set();changed_eps=set();common+=1
        for key in keys:
            group=fg.get(key,'other')
            if a[key]!=b[key]or type(a[key])!=type(b[key]):
                cnt[key]+=1;first.setdefault(key,t)
                change.add(group);first_domain.setdefault(group,t)
                if not same_value(a[key],b[key]):changed_eps.add(group)
                if type(a[key])is float and type(b[key])is float:
                    maxerr[key]=max(maxerr.get(key,0),abs(a[key]-b[key]))
        exact.update(change);approx.update(changed_eps)
        if not change:allfields+=1
        if not change-{'absolute_clocks','runtime_ids'}:fixed+=1
    must(common==1+min(x.num,y.num),'frame coverage')
    return dict(observations=common,frame_count=[x.num,y.num],schema=len(keys),initial_time_offsets=initial,exact_all=allfields,
        except_runtime_ids_and_time=fixed,groups={k:dict(exact_mismatches=exact[k],tol_1e5_mismatches=approx[k],first=first_domain.get(k))for k in (*FIELDS,'other')},
        field_first=first,counts=dict(cnt),max_abs_scalar=maxerr,
        terminal_same=x.end['terminal']==y.end['terminal'])
def tapetest(trace,path):
    raw=np.fromfile(path,'<i4')
    must(len(raw)>=trace.num,'controller longer than script')
    if trace.a is not None:
        must(np.array_equal(raw[:trace.num],trace('mask')),'not the registered controls')
        status=trace.facts()['checks']
        return {**status,'tape_length':len(raw),'compared':trace.num}
    must(trace.end['mode']in ('step','rle'),'no observed masks')
    must(trace.spec['options']['tape']['sha']==sha(path),'source checksum')
    if trace.end['mode']=='step'and trace.witness.exists():
        n=errors=unobserved=0
        for t,v in enumerate(frame_stream(trace)):
            if t:
                must(t==v['frame'],'jump')
                n+=1;errors+=int(raw[t-1]!=v['held']);unobserved+=int(v['sampled']!=262143)
        must(n==trace.num,'unread states')
        return dict(compared=n,held_errors=errors,unread=unobserved)
    return dict(compared=trace.end['state_reads'],held_errors=trace.end['state_reads']-trace.end['matching'],unread=trace.num-trace.end['state_reads'])
def endogenous(a,b):
    # Fixed prefixes only. Both reach and survival must be reported separately.
    p=paired(a,b)
    must(p['commands']['mask']['changed']==0,'action divergence')
    n=p['common'];full=max(a.num,b.num)
    p['coverage']=n/full
    p['normalized']={}
    for key,scale in [('hp',max(1.,a('hpmax')[0],b('hpmax')[0])),('taken',max(1.,a('hpmax')[0],b('hpmax')[0])),
                      ('damage',max(1.,a('damage')[n-1],b('damage')[n-1])),('px',10.),('py',5.)]:
        delta=np.abs(a(key)[:n]-b(key)[:n])/scale
        p['normalized'][key]=dict(common_mean=float(delta.mean()),penalized=float((np.minimum(1.,delta).sum()+full-n)/full))
    for key,v in p['groups'].items():
        v['penalized']=(v['changed']+full-n)/full
    return p
def seed_bootstrap(values,reps=10000,seed=10373):
    v=np.array(values,dtype='f8')
    if not len(v):return dict(n=0,mean=None,interval=None)
    must(np.isfinite(v).all(),'nonfinite')
    a=np.random.default_rng(seed).choice(v,size=(reps,len(v)),replace=True).mean(axis=1)if len(v)>1 else None
    return dict(n=len(v),mean=float(v.mean()),median=float(np.median(v)),
                interval=np.quantile(a,[.025,.975]).tolist() if a is not None else None)
def equivalence(s,limit):
    if s['n']<2:return 'unmeasured'
    if s['interval'][1]<limit:return 'upper-below'
    if s['interval'][0]>limit:return 'lower-above'
    return 'unresolved'
def validate_prefix(a,b,steps,desired):
    # A mismatched prefix must never be treated as a state clone.
    must(a.spec['case']==b.spec['case'] and a.num>=steps>0 and b.num>=steps,'prefix coverage')
    must(a.layout['random']and b.layout['random']and a.layout['body']and b.layout['body'],'incomplete witness')
    must(np.array_equal(a('mask')[:steps],desired[:steps])and np.array_equal(b('mask')[:steps],desired[:steps]),'branch prefix input')
    for q in (a,b):
        must(np.all(q('held')[:steps]==q('mask')[:steps])and np.all(q('sampled')[:steps]==262143),'unread prefix')
    p=paired(a,b)
    names=['mask','held','sampled','bind','pressed','released','unity','unityNext']
    failed=[k for k in names if p['commands'][k]['prefix']<steps]
    failed.extend(k for k,v in p['groups'].items() if v['prefix']<steps)
    return dict(steps=steps,passed=not failed,different=failed,guarantee='only recorded clock, state fields and UnityEngine.Random; hidden states unaudited')
