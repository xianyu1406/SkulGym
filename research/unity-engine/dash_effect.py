"""Evaluate the local effect of a single held dash interval, never a policy or win-rate estimate.
Every observed episode and every disagreement remains in the denominator.
"""
from dash_study import *
from prefix_gate import IDMap,check_pair
from evidence import readrows,GROUPS
from fidelity import tapetest
from collections import Counter
from itertools import islice
from session_health import lane

# All sensors at the decision tick are pre-input. 'hp' etc in a meter row refer
# to the step just issued. No after-input channel enters the press selection.
BEFORE=('room','delta','fixedDt','speed','randomA','randomB','randomC','randomD','proposed')
POST=tuple(k for group in ('position','health','combat','inventory','room')for k in GROUPS[group])+(
    'mask','held','sampled','pressed','released','inputClear','inputDouble','inputRepeat','inputLast')
SIGNALS=('live','ready','held','sampled','pressed','action','hp','cap','shield','taken','damage','sent','defensive',
         'threat','urgency','raw','calibrated','short9','risk','geometry','trajectory','riskBid','guardBid',
         'impactPick','source','veto','nRisk','nForecast','nGuard','nImpact','nTransit','riskAllowed','plannedGuard','hardDelay')
def firstdiff(v):
    x=np.flatnonzero(v)
    return int(x[0])if len(x)else None
def digest_pair(t,u,n):
    must(0<n<=min(t.num,u.num) and t.spec['case']==u.spec['case'],'mapped interval')
    a=IDMap();raw=Counter();bad=Counter();first=None
    for j,(x,y)in enumerate(zip(islice(readrows(t.witness),n),islice(readrows(u.witness),n),strict=True)):
        must(x['frame']==y['frame']==j,'frame offset')
        if j==0:s0=x['unityFrame'];s1=y['unityFrame']
        original,problem=check_pair(x,y,a,s0,s1)
        raw.update(original);bad.update(problem)
        if problem and first is None:first=j
    must(j+1==n,'missing witness rows')
    before={k:firstdiff(t(k)[:n]!=u(k)[:n])for k in BEFORE}
    after={k:firstdiff(t(k)[:n]!=u(k)[:n])for k in POST}
    after['physics']=firstdiff((t('fixedNext')-t('fixed'))[:n]!=(u('fixedNext')-u('fixed'))[:n])
    l=ledger(t);r=ledger(u)
    # Do not compare wall time, CPU cost, object instance IDs or timers as state features.
    preledger={k:firstdiff(l[k][:n]!=r[k][:n])for k in SIGNALS}
    at=lambda vals:min((x for x in vals if x is not None),default=None)
    return dict(n=n,fields=bad,raw=raw,first_field=first,prior=before,post=after,decision=preledger,
          first_prior=at([first,*before.values(),*preledger.values()]),first_post=at(after.values()))
def matches(q,n,prior_only=False):
    # At an intervention index i require i+1 pre-action states but only i post-action states.
    return (q['n']>=n and (q['first_prior']is None or q['first_prior']>=n)and
            (q['first_post']is None or q['first_post']>=n-int(prior_only)))
def window(t,k,h):
    last=k+h-1
    if last>=t.num:return None
    def diff(col):return float(t(col)[last]-t(col)[k-1])
    a=ledger(t)['action'][k+1:k+h]
    return dict(taken=diff('taken'),hp=diff('hp'),gross=diff('damage'),kills=diff('kills'),
             dash=int(np.count_nonzero(a==1)),basic=int(np.count_nonzero(a==2)),skill=int(np.count_nonzero(a==3)),
             physics=int(t('fixedNext')[last]-t('fixed')[k]),game_seconds=float(t('delta')[k:last+1].sum()))
def effect(keep,omit):
    return dict(avoided=omit['taken']-keep['taken'],hp=keep['hp']-omit['hp'],gross=keep['gross']-omit['gross'],
          basic=keep['basic']-omit['basic'],skill=keep['skill']-omit['skill'],dash=keep['dash']-omit['dash'])
def describe(t,version):
    home=t.slot.parent
    s,_=service(home);v=t.spec['options']
    must(t.witness.is_file()and v['extra']==timeline()and s['programs']==[version]and t.num==s['callback_count']==s['controlled_inputs'],'scope')
    log=lane(t.slot,1,False);d=delivery(t);h=ledger(t)
    must(np.array_equal(h['sent'],t('proposed')),'proposal component missing')
    flags=dict(unresolved=any(val for k,val in d.items()if not k.startswith('raw_')),
        query=s['sentinels']['query_faults'],pressure=s['resources']['pressure'],stalled=log['metrics']['stalled'])
    return dict(checks=flags,terminal=t.end['terminal'],actual=t.num,delivery=d,source=sha(t.witness),
       action=sha(t.recording/'actions.bin'),meter=sha(t.slot/'meter-000.f64'),ledger=sha(t.recording/'ledger.bin.gz'),
       code=version,log=log['version'],exceptions=log['types'],latency=s['pacing_us'],cpu=s['aggregate_cpu'],time=s['wall_inclusive'])
def read_case(e,src,commands,spec,program):
    name=src['source'];t=Trace(e/'实验'/name/'slot01')
    base=describe(t,program)
    must(base['source']==src['witness']and base['action']==src['tape']and base['meter']==src['meter']and
         base['ledger']==src['receipt']and src['selected']==select(t),'source or selection drift')
    k=src['selected']['index'];s=dict(source=base,context=src,checked=False)
    if not src.get('runs'):
        s['reason']='no action'if k is None else 'source gate';return s
    end=src['end'];must(end==min(t.num,k+max(HORIZONS)),'horizon')
    raw=t('mask')[:end].astype('<i4');alt,stop=suppress(raw,k)
    must(stop==src['stop'],'interval')
    groups={'keep':[],'omit':[]};rows={};pairs={};series={};observed=True;flags=[]
    if any(base['checks'].values()):flags.append(name)
    for label in src['runs']:
        cmd=commands[label];mode=spec['roles'][label];groups[mode].append(label)
        p=Path(cmd[cmd.index('--tape')+1]);expected=raw if mode=='keep'else alt
        must(p.is_relative_to(e/'work')and sha(p)==spec['input_sha'][label]and p.read_bytes()==expected.tobytes(),'intervention contents')
        v=Trace(e/'实验'/slug(label)/'slot01');series[label]=v
        must(v.end['mode']=='full'and v.spec['options']['frames']==end and v.spec['case']==t.spec['case'],'assigned start')
        tapetest(v,p);r=describe(v,program)
        if any(r['checks'].values()):flags.append(label)
        if v.num<=k:r.update(edge=None,proposed=None);observed=False
        else:
            r.update(edge=bool(int(v('pressed')[k])&DASH),proposed=bool(int(v('proposed')[k])&DASH))
            observed&=r['edge']==(mode=='keep')and r['proposed']
        rows[label]=r
        pairs[label]=digest_pair(t,v,min(v.num,end if mode=='keep'else k+1))
    must(all(len(g)==2 for g in groups.values()),'required replicates')
    c,d=[series[label]for label in groups['omit']]
    omission=digest_pair(c,d,min(c.num,d.num))
    equal=all(matches(x,k+1,True)for x in pairs.values())
    s.update(checked=True,index=k,prefix=equal,observed=bool(observed),flags=flags,paired=pairs,omit_pair=omission,rows=rows,windows={})
    for n in HORIZONS:
        work={key:window(z,k,n)for key,z in series.items()}
        complete=all(value is not None for value in work.values())
        stable=complete and all(matches(pairs[h],k+n)for h in groups['keep'])and matches(omission,k+n)
        allowed=equal and observed and stable and not flags
        v=dict(complete=complete,repeatable=stable,accepted=bool(allowed),runs=work,results=None)
        if allowed:v['results']=effect(work[groups['keep'][0]],work[groups['omit'][0]])
        s['windows'][str(n)]=v
    return s
def summary(cases):
    rows=[r for r in cases.values()if r['checked']]
    totals=dict(assigned=len(cases),observed_action=sum(r['context']['selected']['index']is not None for r in cases.values()),
       replayed=len(rows),same_pre_action=sum(r['prefix']for r in rows),edge=sum(r['observed']for r in rows),
       operational=sum(not r['flags']for r in rows))
    windows={}
    for n in HORIZONS:
        allrows=[r['windows'][str(n)]for r in rows]
        kept=[q['results']for q in allrows if q['accepted']]
        windows[str(n)]=dict(complete=sum(v['complete']for v in allrows),repeatable=sum(v['repeatable']for v in allrows),accepted=len(kept),
              better_taken=sum(v['avoided']>0 for v in kept),more_taken=sum(v['avoided']<0 for v in kept),
              higher_progress=sum(v['gross']>0 for v in kept),lower_progress=sum(v['gross']<0 for v in kept),
              mean={k:statistics.mean(x[k]for x in kept)for k in kept[0]}if kept else None)
    return dict(totals=totals,windows=windows)
def audit(prior,tag,out):
    e=envroot('SKUL_EVIDENCE');q=e/'work'/(slug(tag)+'.json');s=read(q);base=e/'work'/(slug(prior)+'.json')
    panel=e/'基准'/(slug(s['panel'])+'.panel.json');g=read(panel)
    must(s['audit']==read(base)['audit']==versions()and s['source']==sha(base)and s['extra_design']==sha(panel),'locked input')
    must([r['case']for r in s['inputs']]==g['order']and len(s['inputs'])==12,'all starts')
    groups={};program=next(iter(s['versions'].values()));commands={c[0]:c for c in s['jobs']}
    must([c[0]for c in s['jobs']]==[h for u in s['inputs']for h in u.get('runs',[])],'replay coverage')
    for row in s['inputs']:
        k=row['case']
        if row.get('runs'):must([s['roles'][h]for h in row['runs']]==g['options'][k]['sequence'],'precommitted order')
        r=groups[k]=read_case(e,row,commands,s,program)
        print(k,row['selected']['index'],r.get('prefix'),[j for j,u in r.get('windows',{}).items()if u['accepted']],flush=True)
    result=summary(groups)
    save(e/'核验'/(slug(out)+'.json'),dict(registration=sha(panel),primary=60,tape_plan=sha(q),sources=sha(base),
        metadata=g['options'],cases=groups,description=result,
        scope='A retrospective paired screen after isolated action-only replays. No intervention entered a production run. Basic attack and dash indicators use the following h-1 pre-action readings. Progress damage is gross, not enemy HP or kill attribution. No network attribution, reward, policy or win-rate estimate. No input changed after recording except the named bit.'))
    print('COMPLETE',result)
if __name__=='__main__':audit(*sys.argv[1:4])
