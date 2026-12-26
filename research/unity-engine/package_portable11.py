"""Offline stdlib-only reproduction archive with verified actor, campaign and host records."""
from pathlib import Path
import hashlib,json,os,sys,subprocess,tempfile,zipfile
import package_portable10 as v10
from package_portable import digest
ADD=['REPRODUCE_11.md','actor_scaling.py','test_actor_scaling.py','actor_partition.py',
    'cache_contrast.py','test_cache_contrast.py','intervention_summary.py','test_intervention_summary.py',
    'dash_question.py','test_dash_question.py','shelf_bound.py','test_shelf_bound.py','store_funnel.py','test_store_funnel.py',
    'campaign_ledger.py','test_campaign_ledger.py','evidence_report.py','evidence_page.in','test_evidence_report.py','query_pairs.py','test_query_pairs.py','equivalent_visits.py','movement_windows.py','test_movement_windows.py','objective_history.py','test_objective_history.py','rejected_checkpoint.py']
STOCK=['paired_tree_678_26','paired_hero_678_26','cache_boundary27','cache_tree27_single',
    'cache_tree27_series','cache_hero27_single','cache_hero27_series','actor-scale27','actor-stages27',
    'campaigns27','store-ledger27','stock-exposure27','branch-effects27','lookup-pairs27','approach27','boss-proof27','castle-rejected27']
def build(path):
    before=v10.ADD
    try:
        v10.ADD=before+ADD+['matched-results/'+k+'.json'for k in STOCK]
        v10.build(path)
    finally:v10.ADD=before
    with tempfile.TemporaryDirectory()as work:
        area=Path(work).resolve()
        with zipfile.ZipFile(path)as data:
            docs=json.loads(data.read('sources.json'))
            if data.testzip() or len(data.namelist())!=len(docs)+1:raise ValueError('archive')
            if set(data.namelist())!=set(docs)|{'sources.json'}:raise ValueError('manifest')
            for k,v in docs.items():
                p=(area/k).resolve();body=data.read(k)
                if digest(body)!=v or not p.is_relative_to(area)or p.suffix not in ('.in','.py','.md','.json','.css'):raise ValueError(k)
                p.parent.mkdir(exist_ok=True,parents=True)
                with p.open('xb')as dst:dst.write(body)
        env={k:v for k,v in os.environ.items()if not k.upper().startswith(('PYTHON','PILOT_','LAB_','SKUL_','RISK_USE'))}
        tasks=[['-m','unittest','discover','-q'],['evidence_report.py','audit.html']]
        sections=[('cache_contrast',[0,1]),*(('native_capacity_export',[k])for k in range(2,7)),
             ('actor_scaling',[7]),('actor_partition',[8,7]),('campaign_ledger',[9]),
             ('store_funnel',[10]),('shelf_bound',[11]),('intervention_summary',[12]),('query_pairs',[13]),('equivalent_visits',[14]),('objective_history',[15,9]),('rejected_checkpoint',[16])]
        tasks.extend([[fn+'.py',*['matched-results/'+STOCK[n]+'.json'for n in group]]for fn,group in sections])
        for a in tasks:
            r=subprocess.run([sys.executable,'-X','utf8','-B','-S',*a],cwd=area,capture_output=True,env=env,timeout=90,
                 creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt'else 0)
            if r.returncode:raise ValueError((r.stdout+r.stderr).decode('utf8','replace')[-1100:])
            print('REPLAYED',*a,flush=True)
            if a[0]=='-m':print(r.stderr.decode('utf8','replace').strip(),flush=True)
        result=json.loads((area/'audit.sources.json').read_bytes())
        if result['report']!=digest((area/'audit.html').read_bytes())or not all(result['sources'][k]==docs['matched-results/'+k]for k in result['sources']):raise ValueError('report')
        print('CLOSED',len(docs),'SOURCES',len(result['sources']),'TASKS',len(tasks),'HTML',result['report'],'SHA256',digest(path.read_bytes()))
if __name__=='__main__':build(Path(sys.argv[1]))
