"""Match actual Unity updates without planner inference, navigation or loadout decisions."""
from engine_run import *
from service_review import service
from evidence import Trace,paired,distribution,readrows
from fidelity import tapetest
from itertools import combinations
from collections import defaultdict,Counter
from statistics import geometric_mean,median
from session_health import scan
import numpy as np

def projection(a,b):
    report=paired(a,b)
    cols=('held','sampled','pressed','released','mask','bind','unity','unityNext')
    keys=sum(report['commands'][k]['changed']for k in cols)
    d=report['observations']
    equal=bool(not keys and not d['changed']and a.num==b.num and report['terminal_equal']and all(report['endpoint'].values()))
    diagnostics={}
    for key in ['inputRepeat','inputDouble','inputTime','inputClear','actualFixedTime','globalDt']:
        if key in a.columns and key in b.columns:
            n=report['common']
            x=a(key)[:n];y=b(key)[:n]
            diagnostics[key]=int(np.count_nonzero(x!=y))
    # Absolute origin timestamps are stored separately from actual action events.
    return dict(equivalent=equal,command_changes=keys,projected_changes=d['changed'],first=d['first'],
        common=report['common'],groups={k:g['changed']for k,g in report['groups'].items()},
        end={k:v for k,v in report['endpoint'].items()if not v},other=diagnostics)
def assert_unplanned(t):
    must(t.layout['role']=='engine'and t.layout['random']and t.layout['body']and
         t.spec['options']['mode']=='engine'and t.layout['graphics']=='Null','load profile')
    must(np.all(t('proposed')==-1)and all(np.all(t(k)==0)for k in ('observe','decide','record')),'policy present')
    must(not any((t.slot/q).exists()for q in ('ledger.bin.gz','decisions.jsonl','actions.bin')),'unexpected policy log')
    must(np.all(t('unityNext')-t('unity')==1)and np.all(t('bind')==t('unity')),'stale tick')
def inspect_one(folder,arm,checksum,workers,cap):
    z,records=service(folder)
    ensure=read(folder/'safety.json');stats=z['resources']
    must(ensure['no_clients']and ensure['original_binaries_unchanged']and ensure['save_unchanged']and not ensure['faults'],'operating safety')
    samples=list(readrows(folder/'resources.jsonl'))
    alerts=sum(bool(v['pressure']or v.get('early'))for v in samples)
    must(z['controlled_inputs']==z['callback_count']==sum(q['frames']for q in records)and
      all(v==checksum for v in z['programs'])and len(records)==z['slots'],'completed loop coverage')
    lanes=[];views=[]
    for i,r in enumerate(records,1):
        path=folder/('slot%02d'%i);t=Trace(path);assert_unplanned(t);tapetest(t,arm)
        f=t.facts();counts=f['checks']
        must(not any(c for k,c in counts.items()if k not in ('physics','fixed_steps')),'invalid loop')
        if workers:must(t.layout['workers']==workers,'job workers')
        exit=read(path/'exit.json')
        must(exit['removed']and exit['exited']and exit['code']==0 and not exit['forced']and not exit.get('error'),'exit')
        must((t.num==cap or t.end['terminal']!='budget')and t.num<=cap,'unaccounted suffix')
        logs=path/'player.log'
        _,events=scan(logs.read_text(encoding='utf-8-sig',errors='replace').splitlines())
        lanes.append(dict(index=i,frames=t.num,physics=counts['fixed_steps'],workers=t.layout['workers'],
            extent=cap,terminal=t.end['terminal'],elapsed=t.end['wall'],game_s=f['timing']['ingame_s'],
            startup=t.end['startup'],reset=t.end['reset'],shutdown=exit['quit'],masks=f['tape'],cpu=t.end['process_cpu'],
            zero_ai=bool((t('proposed')==-1).all()),meter=sha(path/'meter-000.f64'),layout=sha(path/'meter-000.layout'),
            log=sha(logs),exceptions=Counter(v['kind']+'/'+v['owner']for v in events),callback=sha(path/'callbacks-000.tsv'),
            detail_us={k:f['timing'][k]['mean']for k in ('interval','total','agentTotal','outside','observe','decide','record')},
            outcome={k:t.latest.get(k)for k in ('hp','kills','bossKills','damage','taken','room','chapter')}))
        views.append(t)
    us=z['pacing_us']
    data=dict(label=folder.name,arm=workers,effective=[l['workers']for l in lanes],slots=z['slots'],inputs=z['controlled_inputs'],steps=z['fixed_steps'],
         callbacks=z['callback_count'],active=z['wall_active'],inclusive=z['wall_inclusive'],cpu_per10k=z['active_cpu_10k'],
         rate=z['effective_active_hz'],cold=z['inclusive_hz'],game_rate=z['logic_speed'],overlap=z['overlap_fraction'],
         p95=us['p95'],p99=us['p99'],mean=us['mean'],peak=max(stats['peak_private'].values()),aggregate_peak=stats['sum_private_peak_observed'],
         reserve=stats['minimum'],cpu_observed=stats['CPU_observed'],alarms=alerts,page_growth=stats['page_peak']-stats['page_start'],lanes=lanes,
         finished=all(t.num==cap for t in views),status=sha(folder/'safety.json'))
    return data,views
def contrast(left,right):
    total=lambda a,k:sum(v[k]for v in a)
    def stats(a):
        return dict(replicates=len(a),actual=total(a,'inputs'),rate=total(a,'inputs')/total(a,'active'),
          cold=total(a,'inputs')/total(a,'inclusive'),game_rate=sum(x['active']*x['game_rate']for x in a)/total(a,'active'),
          median_cpu10k=median(v['cpu_per10k']for v in a),high=max(v['peak']for v in a),p95=median(v['p95']for v in a),
          p99=median(v['p99']for v in a),spread=[min(v['rate']for v in a),max(v['rate']for v in a)])
    a,b=stats(left),stats(right)
    return dict(base=a,candidate=b,rate_ratio=b['rate']/a['rate'],time_saved=1-a['rate']/b['rate'],
         cold_ratio=b['cold']/a['cold'],paired_geomean=geometric_mean(v['rate']for v in right)/geometric_mean(v['rate']for v in left))
def audit(name,output):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json');s=read(p)
    proof=p.parent/(name+'-receipts');dispatch=read(proof/'protocol.json')
    must(dispatch['protocol']==sha(p)and dispatch['suite']==s['runner']==sha(here/'suite.py')and
         s['protocol']==sha(here/'engine_grid.py')and s['source']==sha(e/'work/layerbase01.json')and
         sha(e/'基准/design02.json')==s['design'],'experiment versions')
    rows=[];contrasts=[]
    for number,block in enumerate(s['blocks']):
        jobs=s['jobs'][4*number:4*number+4];case=block['case']
        a,b=s['workers'];counts=[];captures=[];group=[]
        recording=e/'实验'/block['source']/'slot01/actions.bin'
        must(sha(recording)==block['sha'],'recording')
        for job in jobs:
            h=e/'实验'/job[0];z=read(proof/(h.name+'.json'));x=read(h/'manifest.json');o=x['options']
            must(z['exit']==0 and z['label']==job[0]and len(z['hashes'])==4 and all(sha(h/f)==v for f,v in z['hashes'].items()),'receipt')
            must(o['threads']==int(job[job.index('--threads')+1])and o['extra']==s['extra']and o['mode']=='engine'and
                 o['case']==case and o['frames']==block['frames']and o['batch']==960 and o['build']==s['actor']and
                 o['tape']['sha']==block['sha']and x['case']==read(e/'基准/design02.json')['cases'][case],'fixed experiment')
            row,streams=inspect_one(h,recording,s['versions'][s['actor']],o['threads'],o['frames'])
            must(len(streams)==1 and o['repeats']==1,'solo benchmark')
            row.update(receipt=sha(proof/(h.name+'.json')),case=case)
            rows.append(row);counts.append(o['threads']);captures.append(streams[0]);group.append(row)
        must(counts==([b,a,a,b]if number%2 else[a,b,b,a]),'order')
        pairs=[dict(left=i,right=j,within=counts[i]==counts[j],**projection(captures[i],captures[j]))for i,j in combinations(range(4),2)]
        valid=all(v['equivalent']for v in pairs)and all(v['finished']and not v['alarms']and not v['page_growth']for v in group)
        stats=contrast([v for v in group if v['arm']==a],[v for v in group if v['arm']==b])if valid else None
        contrasts.append(dict(case=case,pairs=pairs,qualified=valid,stats=stats))
        print('CASE',case,'complete',valid,'inputs',sum(v['inputs']for v in group),'matching',sum(v['equivalent']for v in pairs),'/',len(pairs),stats)
    save(e/'核验'/(slug(output)+'.json'),dict(study=sha(p),code=sha(Path(__file__)),measured=rows,contrasts=contrasts,
       meaning='Native logic frame rate with measurement and fixed tape. No policy execution. Eligible only for all six pairwise matched state projections, completed budgets and no pressure. No full determinism or task success inference.'))
if __name__=='__main__':audit(*sys.argv[1:3])
