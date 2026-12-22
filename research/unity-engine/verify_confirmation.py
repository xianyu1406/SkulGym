"""Recompute the confirmatory aggregation without running a game or touching any save."""
from engine_run import read,must
from confirm_review import effect
from fidelity import seed_bootstrap
import math,statistics,sys
from pathlib import Path
from collections import Counter

def check(folder):
    data=read(folder/'paired.json');effects=read(folder/'effects.json')
    rows=data['records'];pairs=data['paired']
    must(len(rows)==effects['observations']==96 and len(pairs)==effects['starts']==24 and effects['missing']==[],'coverage')
    must(sum(q['frames']for q in rows)==effects['actual_inputs'],'frame count')
    must(dict(Counter(q['arm'][0]+'_'+q['terminal']for q in rows))==effects['endpoints'],'endpoints')
    must(len(set(r['case']for r in pairs))==24,'initial conditions')
    shorter=0
    for batch in pairs:
        records={r['arm']:r for r in rows if r['case']==batch['case']}
        must(set(records)=={'a1','a2','b1','b2'},'arm coverage')
        n=min(r['frames']for r in records.values())
        must(batch['common']==n>0,'matched prefix')
        must(all(r['frames']<=r['script_frames']and math.isclose(n/r['common_seconds'],r['common_rate'])for r in records.values()),'periods')
        shorter+=int(n<records['a1']['script_frames'])
        for key,rate in batch['ratios'].items():
            v=math.sqrt(records['b1'][key]*records['b2'][key]/(records['a1'][key]*records['a2'][key]))
            must(math.isclose(v,rate,rel_tol=1e-12),'invalid ratio')
        for name,ia,ib in [('aa','a1','a2'),('bb','b1','b2'),('a1b1','a1','b1'),('a2b2','a2','b2'),('a1b2','a1','b2'),('a2b1','a2','b1')]:
            a=records[ia];b=records[ib];m=batch['pairs'][name]
            must(m['common']==min(a['frames'],b['frames'])and math.isclose(m['coverage'],m['common']/max(a['frames'],b['frames'])),'coverage')
            must(m['terminal_disagreement']==(a['terminal']!=b['terminal']),'terminal status')
            must(0<=m['observable_drift']<=1,'distance domain')
    must(shorter==effects['shorter_any'],'short records')
    for role,model in effects['arm_medians'].items():
        for field,v in model.items():
            must(statistics.median(r[field]for r in rows if r['arm'][0]==role)==v,'median')
    for k,q in effects['performance'].items():
        rates=[v['ratios'][k]for v in pairs]
        s=seed_bootstrap([math.log(x)for x in rates])
        must(math.isclose(s['mean'],math.log(q['geometric_ratio']),abs_tol=1e-14),'point estimate')
        must(all(math.isclose(math.exp(u),v,rel_tol=1e-12)for u,v in zip(s['interval'],q['interval'])),'interval')
        must(sum(v>1 for v in rates)==q['above_one'],'signs')
    for key,q in effects['outcomes'].items():
        a=effect([b['pairs']for b in pairs],key)
        for name,v in q.items():
            if isinstance(v,dict):
                for k in ('mean','median'):
                    must(math.isclose(a[name][k],v[k],rel_tol=1e-12,abs_tol=1e-14),'distance estimate')
                must(all(math.isclose(x,y,rel_tol=1e-12,abs_tol=1e-14)for x,y in zip(a[name]['interval'],v['interval'])),'distance interval')
            else:must(a[name]==v,'randomization')
    print('PASS 24 independent starts, 96 launches, 144 contrasts, timing and uncertainty',effects['actual_inputs'])
if __name__=='__main__':check(Path(sys.argv[1])if len(sys.argv)>1 else Path(__file__).parent/'data/worker-confirmation')
