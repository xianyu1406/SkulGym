"""Offline accounting only. No private paths or local imports required."""
import json
from pathlib import Path

def check(a):
    def ok(v):
        if not v:raise ValueError('inconsistent outcome accounting')
    ops=a['attempts'];states=ops['statuses']
    count=sum(a['covered_cells'].values())
    ok(count==a['n']==ops['closed']==sum(states[k]for k in ('victory','death','stalled')))
    ok(count+a['disputed']==ops['assigned_units']and a['disputed']==states['audit_dispute'])
    ok(ops['assigned_units']+a['untouched']==a['count']==100*len(a['covered_cells']))
    ok(sum(states.values())==ops['scheduled']==ops['recorded']+ops['cost_unknown'])
    ok(ops['recorded']==ops['CPU_episodes']+ops['unmetered_CPU_count'])
    ok(0<=a['complete_blocks']<=min(a['covered_cells'].values())and a['complete_blocks']<=a['pairs'])
    ok(sum(t['inputs']for t in a['runs'])==a['inputs']and sum(t['matched']for t in a['runs'])==a['probes'])
    ok(max(t['wrapper_s']for t in a['runs'])<=a['elapsed']and a['peak_clients']==len(a['runs']))
    ok(len({v['frame']for v in a['history']})==1 and len(a['history'])==2)
    return count
if __name__=='__main__':
    source=json.loads(Path(__file__).with_name('account.json').read_bytes())
    print('PASS accounting',check(source),'verified',source['disputed'],'disputed',source['untouched'],'unissued')
