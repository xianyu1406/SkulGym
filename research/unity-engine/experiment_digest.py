"""Publish aggregate measurements without client files, save files or per-frame payloads."""
from engine_run import read,sha,save,envroot,must
from pathlib import Path
import statistics,itertools,sys

def digest(root):
    src=root/'核验';used={}
    def pull(q):
        p=src/q
        used[q]=sha(p)
        return read(p)
    pool=pull('pool03/summary.json')
    live=pull('pool_live01/summary.json')
    blocks=pull('pool_live01/paired.json')
    sensitivity=pull('sensitivity_pool01.json')
    detection=pull('typed_checks01/query-checks.json')
    census=pull('hierarchy02/summary.json')
    hardware=[pull(t+'/result.json')for t in ('gpu03','gpu04','gpu05')]
    maps=pull('native_control01.json')
    branches=pull('branch_analysis01/replay.json')
    timing=pull('menu01/menu.json')
    contacts=pull('order01/rounds.json')
    relationships=pull('order01/comparisons.json')
    costs=pull('../成本/snapshot03/summary.json')
    hit={}
    for ref,v in contacts['observations'].items():
        note=v['419']
        # Rank by pre-impact health, no runtime identities or coordinates.
        rank=[x[5] for x in note['actual_order']]
        hit[ref]=dict(workers=contacts['settings'][ref]['workers'],pre_health=rank,draws=note['rolls'],applied=note['applied'],
             end=note['damage_end'],start=note['player'][5],admissible=any(z['matched']for z in relationships['all_comparisons']if
                 z['tick']==419 and ref in (z['left'],z['right'])))
    by={}
    for key,t in census.items():
        c=t['calls']
        by[key]={field:c[field]for field in ('queries','original_us','alternative_us','bad','identical','errors')}
    matrix=[dict(arm=row['arm'],case=row['case'],frames=row['frames'],terminal=row['terminal'],metrics=row['measure'],
               callback={k:row['callback'][k]for k in ('frames','callbacks','missingOrMultiple')},checks=row['checks']) for row in blocks['items']]
    node=dict(source=used,blocks=blocks['blocks'],matrix=matrix,intervention=live,sensitivity=sensitivity['groups'],
         contacts=hit,pool=pool,hierarchy=by,typed=detection['guard'],boot=timing['entries'],
         native=[{k:r[k]for k in ('left','right','common','first_fields','first','agreed')}for r in maps['values']],
         branch=[{k:r[k] for k in ('run','process','arm','trial','eligible','prefix','extra','signals_match','duration_to_gate',
                      'check','reset','prefix_replay','suffix','first')}for r in branches['cases']],
         gpu=[{k:r[k]for k in ('host_us','gpu_us','observations','values','different','maximum','changes_at_half','speed','consumed')}for r in hardware],
         capacity={k:costs[k]for k in ('closed','counter','admitted','clean_exits','failed','measured_frames','submitted_hours','cpu_hours_lower','low','high')})
    return node

def validate(m):
    import math
    from block_review import interval
    live=m['intervention'];cases=m['blocks'];items=m['matrix']
    must(len(items)==36 and len(cases)==9 and sum(v['frames']for v in items)==live['frames']==375879,'block extent')
    must(all(v['callback']['frames']==v['frames']==v['callback']['callbacks']and not v['callback']['missingOrMultiple']for v in items),'callback')
    must(all(not any(v['checks'][f]for f in ('gaps','bind_errors','held_errors','unread','sensor_errors','game_time_errors'))for v in items),'binding')
    for k,r in live['ratios'].items():
        for scenario in cases:
            strata={role:[v['metrics'][k]for v in items if v['case']==scenario['case']and v['arm'][0]==role]for role in 'ab'}
            must(all(len(a)==2 for a in strata.values()),'balancing')
            ratio=statistics.geometric_mean(strata['b'])/statistics.geometric_mean(strata['a'])
            must(math.isclose(ratio,scenario['ratio'][k],rel_tol=1e-12),'ratio')
        q=interval([s['ratio'][k]for s in cases])
        must(math.isclose(q['estimate'],r['estimate'])and all(math.isclose(x,y)for x,y in zip(q['interval'],r['interval'])),'bootstrap')
    for group,q in m['sensitivity'].items():
        matching=[s for s in cases if s['case']in q['cases']]
        must(len(matching)==q['n']and math.isclose(interval([s['ratio']['active']for s in matching])['estimate'],q['estimates']['active']['estimate']),'strata')
    pool=m['pool']['total']
    must(sum(t['count']for t in pool.values())==18176 and not any(t['unequal']for t in pool.values()),'oracle')
    must(sum(t['queries']for t in m['hierarchy'].values())==9351 and all(t['queries']==t['identical']and not t['errors']for t in m['hierarchy'].values()),'census')
    must(m['typed']['typed']['sampled']==27825 and not m['typed']['typed']['faults'],'active replay prerequisites')
    h=m['contacts'];valid=[v for v in h.values()if v['admissible']]
    must(len(h)==8 and len(valid)==7,'eligibility')
    diffs=[]
    for a,b in itertools.combinations(valid,2):
        must(sorted(a['pre_health'])==sorted(b['pre_health'])and len(set(a['pre_health']))==4,'matched health')
        for sample in (a,b):
            # This is a specific calibrated event, not a formula for all abilities.
            must(sample['end']==sample['start']+sum(sample['draws']),'game running counter')
            must(sample['applied']==[min(hp,raw)for hp,raw in zip(sample['pre_health'],sample['draws'])],'observed reductions')
            must(sum(sample['applied'])==32,'same total health removed here')
        order=a['pre_health']!=b['pre_health']
        assign=dict(zip(a['pre_health'],a['applied']))!=dict(zip(b['pre_health'],b['applied']))
        diffs.append([order,assign,a['end']!=b['end']])
    must([sum(x)for x in zip(*diffs)]==[19,15,14],'multi-hit delivery')
    must(len(m['native'])==3 and all(p['common']==2880 for p in m['native']),'restore')
    rows=m['branch'];must(len(rows)==12 and sum(not v['eligible']for v in rows)==8,'branch trials')
    must(all((v['extra']>0)==v['eligible']for v in rows),'rejected suffix played')
    must(len(m['boot'])==8 and all(x['first_divergence']is None and x['coverage']==1. and not x['action_errors']for x in m['boot']),'startup')
    for gpu in m['gpu']:
        must(gpu['values']==4*gpu['observations']==12288 and gpu['different']==0,'prediction identity')
        must(all(math.isclose(gpu['host_us'][q]['median']/gpu['gpu_us'][q]['median'],v)for q,v in gpu['speed'].items()),'device timings')
        must(min(int(q)for q,r in gpu['speed'].items()if r>1)==32,'measured crossover')
    print('PASS worker blocks, whole-tick audit, queries, target order, native controls, rejection gate, title and device crossover')

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='collect':
        root=envroot('SKUL_EVIDENCE')
        node=digest(root);validate(node)
        save(root/'核验/engineering-nodes.json',node)
    else:validate(read(Path(__file__).parent/'data/engineering-nodes.json'))
