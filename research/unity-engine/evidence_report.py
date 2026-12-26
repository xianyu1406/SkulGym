"""Offline report, reconstructed from published transaction and engine evidence."""
from pathlib import Path
from native_capacity_export import reconstruct
from cache_contrast import measure
from equivalent_visits import verify as approach
from query_pairs import verify as object_queries
from capacity_choice import choose
from actor_scaling import evaluate as actors
from actor_partition import load as windows
from campaign_ledger import evaluate as journeys
from rejected_checkpoint import verify as refused
from objective_history import verify as verified_goals
from store_funnel import evaluate as purchases
from intervention_summary import grouped
from era_contrast import compute
import sys,json,math,hashlib
HERE=Path(__file__).resolve().parent
CASES=('tree','hero')
def guard(x,k):
    if not x:raise ValueError(k)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def panel(rows):
    guard(sorted(r['width']for r in rows)==list(range(1,len(rows)+1)),'contiguous')
    decision={mode:[choose(rows,mode,i)['choice']['width']for i in range(1,len(rows)+1)]for mode in ('throughput','cold')}
    return dict(rows=sorted(rows,key=lambda a:a['width']),decisions=decision)
def actuator(q,case):
    table=q['tables'][case]
    rows=[]
    for w,x in table.items():
        n=int(w)
        rows.append(dict(width=n,depth=1 if n==1 else 2,qualified=True,active_hz=x['active'],cold_hz=x['cold'],
            p95=x['p95'],p99=x['p99'],group_private=x['peak_together'],private_high=x['peak'],
            mean_concurrency=x['concurrency'],cpu10k=x['cpu'],frames=x['controls'],clients=x['clients'],
            min_hz=x['low_hz'],max_hz=x['high_hz'],batches=q['replicas'],commit_min=x['minima']['available'],
            free_min=x['minima']['free'],all_active=x['all_active'],exposed=x['exposed'],including_wrapper=x['dispatch']))
    return panel(rows)
def compile_data(path):
    sources={}
    def read(k):
        f=path/(k+'.json');sources[f.name]=sha(f)
        return json.loads(f.read_bytes())
    def pure(k,c,policy,widths):
        x=read(k)
        guard(x['schema']=='native-capacity/1'and reconstruct(x['batches'])==x['stats']and sorted(map(int,x['stats']))==widths,'raw capacity')
        guard(all(t['load']['placement']==policy and t['load']['workers']==1 and t['load']['scene']==c and
            t['load']['cold_depth']==1 for t in x['batches']),'scene')
        return x
    fixed={};paired={}
    for c in CASES:
        one=pure('cache_'+c+'27_single',c,'os',[1])
        many=pure('cache_'+c+'27_series',c,'group',list(range(2,9)))
        first,second=(r['batches'][0]['load'].copy()for r in (one,many))
        first.pop('placement');second.pop('placement')
        guard(first==second,'common single and multi task')
        fixed[c]=panel([dict(r,depth=1,qualified=True)for t in (one,many)for r in t['stats'].values()])
        confirmation=measure(read('paired_'+c+'_678_26'))
        guard(confirmation['case']==c and set(confirmation['rows'])=={'6','7','8'}and
            all(v['eligible']and v['candidate']==many['stats'][k]for k,v in confirmation['rows'].items()),'same paired subset')
        paired[c]=confirmation
    edge=pure('cache_boundary27','tree','group',[7,8,9])
    hist=read('engine-era-26');era=compute(hist['samples'])
    guard(era==hist['result']and all(v['comparable']for v in era['scenes'].values()),'previous recipe')
    actor_data=read('actor-scale27');a=actors(actor_data);timing=windows(read('actor-stages27'),actor_data)
    agent={c:actuator(a,c)for c in CASES}
    q=read('campaigns27');cost=journeys(q);checks=verified_goals(read('boss-proof27'),q)
    receipt=read('store-ledger27');shop=purchases(receipt)
    guard(len(shop)==3 and sum(v['visits']for v in shop)==17 and sum(v['confirmed_shelf']for v in shop)==5,'two markets and null check')
    branch=read('branch-effects27');control=grouped(branch)
    guard(control==branch['summary'],'causal probe')
    out=dict(engine=fixed,actor=agent,timing=timing,pickup=approach(read('approach27')),queries=object_queries(read("lookup-pairs27")),boundary=edge['stats'],work={k:v for k,v in a.items()if k!='tables'},
           paired=paired,era=era,campaigns=[dict(start=z['start'],attempts=[{k:v for k,v in r.items()if k!='source'} for r in z['attempts']],met=z['met'])for z in q['campaigns']],
           costs=cost,shop=shop,probe=control,objectives=checks,rejected=refused(read("castle-rejected27")))
    return out,sources
def render(d):
    t=(HERE/'evidence_page.in').read_text(encoding='utf8')
    raw=json.dumps(d,ensure_ascii=True,separators=(',',':'),allow_nan=False)
    guard(t.count('@@DATA@@')==1 and not any(x in raw for x in ('<','>','&','@@')),'template injection')
    page=t.replace('@@DATA@@',raw)
    guard(not any(x in page for x in ('fetch(','https:','http:','<iframe','<link','src=','@@','WebSocket','XMLHttpRequest')),'offline')
    return page
def write(out):
    d,s=compile_data(HERE/'matched-results')
    page=render(d)
    meta=out.with_suffix('.sources.json')
    guard(not out.exists()and not meta.exists(),'existing file')
    with out.open('x',encoding='utf8',newline='\n')as f:f.write(page)
    with meta.open('x',encoding='utf8',newline='\n')as f:
        json.dump(dict(report=sha(out),sources=s,code=sha(Path(__file__)),template=sha(HERE/'evidence_page.in')),f,indent=1,sort_keys=True)
    print('VERIFIED',len(s),sha(out))
if __name__=='__main__':write(Path(sys.argv[1]))
