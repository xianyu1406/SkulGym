"""Cross-check the independent player's recorded controls and native per-frame callbacks.
A chosen trajectory is an integration observation and never a matched speed measurement.
"""
from actor_study import *
import csv,gzip,base64
import numpy as np

FIELDS=('tick unity fixed room requested held pressed released sampled bind unityAfter fixedAfter roomAfter '
        'x y footX footY hp maxHp shield damage taken kills bosses gold bones enemyCount cleared blocked dialogue interacting '
        'hasDash invulnerable dashCd risk9 expectedStrike skull second map time scale fixedDt step_dt globalDt reading planning '
        'journal before end work heap predictions0 predictions1 harm3 harm21 exposed9 legacyRisk impactOffset forecastActor guardResponses policyAction why hasInvulnerability').split()
def load_actor(folder):
    info=(folder/'actor.columns').read_text(encoding='utf-8-sig').splitlines()
    fields=info[0].split();must(fields==FIELDS and len(fields)==63,'schema')
    hz,workers=map(int,info[1:]);must(hz>0 and workers>0,'runtime')
    arr=np.fromfile(folder/'actor.f64',dtype='<f8').reshape(-1,len(fields))
    must(len(arr)>0 and np.isfinite(arr).all(),'body')
    labels={0:''}
    for line in (folder/'actor.labels').read_text(encoding='utf-8-sig').splitlines():
        idx,string=line.split('\t');i=int(idx)
        must(0<i<16385 and i not in labels,'label')
        labels[i]=base64.b64decode(string,validate=True).decode('utf8')
    return {k:arr[:,j]for j,k in enumerate(fields)},hz,workers,labels

def spans(flags):
    boundaries=np.diff(np.r_[False,flags,False].astype('i1'))
    p=np.flatnonzero(boundaries==1);end=np.flatnonzero(boundaries==-1)
    if not len(p):return dict(longest=0,over_one_second=0,windows=[])
    lengths=end-p
    ids=np.argsort(-lengths)[:5]
    return dict(longest=int(lengths.max()),over_one_second=int(lengths[lengths>=60].sum()),windows=[[int(p[j]),int(end[j])]for j in ids])
def inspect_updates(m,hz,buttons):
    n=len(buttons);must(n>0 and len(m['tick'])==n and np.array_equal(m['tick'],np.arange(n)),'frame IDs')
    must(np.all(m['unityAfter']==m['unity']+1)and np.all(np.diff(m['unity'])==1)and
       np.all(m['fixedAfter']>=m['fixed'])and np.array_equal(m['fixedAfter'][:-1],m['fixed'][1:]),'clock')
    must(np.all((buttons>=0)&(buttons<(1<<18))&((buttons&3)!=3)&((buttons&12)!=12))and
       np.array_equal(buttons,m['requested']),'sent masks')
    must(np.all(m['end']-m['before']==m['work'])and np.all(m['work']>0)and
       np.all(m['before'][1:]>=m['end'][:-1])and m['before'][0]==0,'elapsed scope')
    parts=m['reading']+m['planning']+m['journal']
    must(np.all(parts<=m['work'])and all(np.all(m[k]>=0)for k in ('reading','planning','journal')),'timer')
    gaps=np.diff(np.r_[0,m['end']])*1e6/hz
    raw=m['held'].astype(np.int64)
    errors={'masks':int(np.count_nonzero(raw!=buttons)),'stale':int(np.count_nonzero(m['bind']!=m['unity'])),
       'sampling':int(np.count_nonzero(m['sampled']!=(1<<18)-1))}
    actual=int(np.sum(m['fixedAfter']-m['fixed']))
    moves=np.logical_xor((buttons&1)!=0,(buttons&2)!=0)
    clear=(m['blocked']==0)&(m['dialogue']==0)&(m['interacting']==0)&(m['scale']>0)
    unchanged=np.r_[False,(abs(np.diff(m['footX']))+abs(np.diff(m['footY']))<1.e-4)&
       (np.diff(m['room'])==0)&(np.diff(m['damage'])==0)&(np.diff(m['taken'])==0)]
    return dict(verified=not any(errors.values()),fixed_steps=actual,errors=errors,
        time_s=m['end'][-1]/hz,active_s=m['work'].sum()/hz,rate_samples=len(gaps),p95_us=float(np.percentile(gaps,95)),
        p99_us=float(np.percentile(gaps,99)),max_us=float(np.max(gaps)),mean_us=float(np.mean(gaps)),
        instrumented_us={k:float(m[k].mean()*1e6/hz)for k in ('reading','planning','journal','work')},
        attacks=int(np.count_nonzero(buttons&64)),dash_pressed=int(np.count_nonzero(m['pressed'].astype(np.int64)&32)),
        damage_ticks=int(np.count_nonzero(np.diff(m['taken'])>0)),swaps=int(np.count_nonzero(np.diff(m['skull'])!=0)),
        unblocked_static_with_input=spans(clear&moves&unchanged),unblocked_static=spans(clear&unchanged))

def audit(tag,i):
    d,e,p,s,r,book=open_study(tag,i);k=r['label'];h=e/'实验'/k;f=h/'slot01'
    rec=book/(k+'.json');q=read(rec);meta=read(h/'manifest.json');entry=book/(k+'.entry.json');safe=read(h/'safety.json')
    must(not q['code']and q['study']==meta['study']==sha(p) and len(q['hashes'])==4 and
         all(sha(h/n)==x for n,x in q['hashes'].items()) and meta['intake']==sha(entry)and read(entry)['permitted'],'dispatch')
    must(safe['no_clients']and safe['original_binaries_unchanged']and safe['save_unchanged']and not safe['faults']and
         safe['resources']==sha(h/'resources.jsonl'),'safety')
    cfg=read(f/'actor-config.json');ad=read(f/'admission.json');end=read(f/'exit.json')
    must(ad['dll']==s['program']==cfg['application']==meta['program']and cfg['player']==s['player'] and len(cfg['models'])==12
         and cfg['ablation']=='full'and not cfg['current_save']and meta['case']==r['initial']and
         meta['options']['threads']==r['workers']and meta['options']['mode']=='auto' and meta['options']['tape']is None,'identity')
    must(end['exited']and end['profile_same']and end['removed']and not end['forced']and not end['code']and not end['error'],'closed')
    live=read(f/'e000/result.json');timing=read(h/'timing.json');n=live['frames'];final=read(f/'e000/latest.json')
    must(live==timing['record']and n==final['frame']==timing['frames']and 0<n<=r['frames']and
         (n==r['frames']or live['terminal']in ('death','victory','stop')),'exposure')
    with (f/'callbacks-000.tsv').open(encoding='utf-8-sig')as stream:
        callbacks=[{k:int(v)for k,v in raw.items()}for raw in csv.DictReader(stream,delimiter='\t')]
    must(len(callbacks)==1,'callback sample')
    a=callbacks[0];must(a['frames']==a['callbacks']==n and not any(a[k]for k in ('missingOrMultiple','late','extra'))and
       a['maxGap']<=1 and a['firstFailure']==-1 and (f/'actor.stop').read_text('utf-8-sig')==str(n)+' 0','callbacks')
    series,hz,workers,labels=load_actor(f)
    buttons=np.fromfile(f/'actions.bin',dtype='<i4')
    must(len(buttons)==n and workers==(r['workers']or psutil.cpu_count()-1),'effective workers')
    metrics=inspect_updates(series,hz,buttons);last=-1;entries=0
    with gzip.open(f/'states.jsonl.gz','rt',encoding='utf-8-sig')as sf:
        for line in sf:
            state=json.loads(line);index=state['frame']
            must(last<index<n and not state.get('sensorError')and state['difficulty']==final['difficulty']and
              state['seed']==final['seed']and state['traits']==final['traits'],'nonterminal state snapshots')
            must(series['room'][index]==state['room']and abs(series['hp'][index]-state['hp'])<1.e-3,'state observation')
            last=index;entries+=1
    must(entries and live['wall']>0 and metrics['time_s']<=live['wall']+.01 and
         all(set(v.astype(int))<=labels.keys()for v in [series[k]for k in ('map','skull','second','policyAction','why')]),'emission')
    resources=list(readrows(h/'resources.jsonl'))
    must(not any(z['pressure']or z.get('early')for z in resources)and len({z['page_total']for z in resources})==1,'guard alert')
    stats={k:min(x[k]for x in resources)for k in ('available','free','system_disk','gpu_free')}
    stats['peak_private']=max(v['peak_private']for z in resources for v in z['processes'].values())
    files=['actor.columns','actor.f64','actor.labels','actor.stop','actor-config.json','actions.bin','callbacks-000.tsv','states.jsonl.gz',
           'exit.json','admission.json','e000/entry.json','e000/latest.json','e000/result.json']
    initial=read(f/'e000/entry.json')
    delta=series['predictions1']-series['predictions0']
    must(np.all((delta>=0)&(delta==np.floor(delta))) and np.array_equal(series['predictions0'][1:],series['predictions1'][:-1])
        and int(series['predictions0'][0])==0 and int(delta.sum())==int(series['predictions1'][-1]),'model invocation counters')
    valid=delta>=1
    if 'sequencePredictions'in final:must(int(delta.sum())==int(final['sequencePredictions']),'terminal counter')
    metrics['observation']=dict(predictions=int(delta.sum()),frames_with_prediction=int(valid.sum()),more_than_one=int((delta>1).sum()),absent=int((~valid).sum()),
      nonzero9=int(np.count_nonzero(valid&(series['risk9']!=0))),
      nonzero21=int(np.count_nonzero(valid&(series['harm21']!=0))),
      forecast=int(np.count_nonzero(series['forecastActor']!=0)),
      guard_responses=int(series['guardResponses'][-1]),
      nonempty_decisions=int(np.count_nonzero(series['why'])),
      invulnerability_coverage=int(np.count_nonzero(series['hasInvulnerability'])))
    return dict(source=sha(rec),measurement={key:sha(f/key)for key in files},workers=workers,actual=n,target=r['frames'],
        case=r['case'],safety=stats,controls=metrics,events=entries,active_hz=n/live['wall'],active_s=live['wall'],
        startup=live['startup'],reset=live['reset'],inclusive=timing['wall'],cpu_s=live['process_cpu'],
        progress={key:final.get(key)for key in ('hp','kills','bossKills','damage','taken','healing','chapter','room','skull','nextSkull','items','bones','gold','resultSource')},
        start={key:initial.get(key)for key in ('difficulty','hp','room','chapter','skull','traits','tech')},
        terminal=live['terminal'],accepted=metrics['verified'])
def report(tag,name):
    d,e,p,s,_,book=open_study(tag,0)
    all_rows=[]
    for i,r in enumerate(s['allocation']):
        q=audit(tag,i)
        must(q==read(book/(r['label']+'.verified.json')),'independent audit')
        all_rows.append(q)
        print(q['case'],q['workers'],q['actual'],q['terminal'],q['controls']['errors'],q['progress']['room'],round(q['active_hz'],2))
    ok=all(q['accepted']for q in all_rows)
    if s['scope']=='smoke':ok=ok and all(q['actual']==q['target']for q in all_rows)
    save(e/'核验'/(slug(name)+'.json'),dict(study=sha(p),accepted=ok,scope=s['scope'],program=s['program'],player=s['player'],
         software=binding(),rows=all_rows,meaning='Local integrated player engineering. Independent actions, bounded game profiles. Timing is end-to-end behavior, not an equal trajectory speed contrast. No formal outcomes, no generalization or stable progression claim.'))
if __name__=='__main__':report(*sys.argv[1:3])
