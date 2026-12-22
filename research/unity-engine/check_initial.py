"""Recompute instrumented timing summaries and proof totals; does not start a game."""
from pathlib import Path
import statistics,json,math,hashlib,unittest,sys
from collections import Counter
from itertools import product
def must(ok,reason):
    if not ok:raise ValueError(reason)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(folder):
    doc=json.loads((folder/'initial-snapshot.json').read_bytes())
    p=folder.parent/'local-return'
    source=json.loads((folder/'source_map.json').read_bytes())
    if p.is_dir():
        must(len(source['files'])==159 and all(sha(p/k['path'])==k['sha']for k in source['files'].values()),'original code')
    a=doc['concurrency'];w={1,2,4,8,31}
    must(len(a)==30 and {(q['workers'],q['block'])for q in a}==set(product(w,range(1,7))),'balanced blocks')
    must(all(q['frames']==7200 and not any(q[k]for k in ('unity_gaps','input_errors','sensor_errors')) for q in a),'trace integrity')
    must(all(len({q['scenario']for q in a if q['block']==i})==1 for i in range(1,7)),'workload pairing')
    med=statistics.median
    out={}
    for k in sorted(w):
        entries=[q for q in a if q['workers']==k]
        out[str(k)]=dict(fps=med(z['frames']/z['active_s']for z in entries),cpu_10k=med(10000*z['cpu_s']/z['frames']for z in entries),
            cold=med(z['frames']/z['outer_s']for z in entries),memory=med(z['peak']for z in entries),
            p95=med(z['p95']for z in entries),p99=med(z['p99']for z in entries))
    for tag,n,bad in [('idx',6392,805),('pool',6393,0)]:
        d=[q for q in doc['indices']if q['method']==tag]
        must(len(d)==12 and sum(r['checks'] for r in d)==n and sum(r['disagree'] for r in d)==bad,'index parity')
    native=doc['native_steps']
    must(len(native)==3 and all(z['compared']==1920 and not(z['unread']or z['held_errors'])for z in native),'raw input')
    must([z['first_changed']for z in native]==[None,420,420],'frozen disagreement')
    dual=doc['dual']
    must(sum(z['count']for z in dual)==4572 and sum(z['direct']for z in dual)==1682496 and all(z['count']*368==z['direct'] for z in dual),'wire')
    rpc={}
    for mode,wire in product(['step','rle','auto'],['text','bin']):
        rows=[q for q in doc['rpc']if q['kind']==mode and q['backend']==wire]
        must(len(rows)==3 and all(r['messages']>0 and r['outer_s']>r['active_s']>0 for r in rows),'RPC sampling')
        rpc[mode+'_'+wire]=med(t['frames']/t['active_s']for t in rows)
    hot=doc['restarts']
    must(all(r['same'] for r in hot if r['kind']=='reset_tree01') and any(not r['same'] for r in hot if r['kind']=='hot_combat01'),'hot reset divergence')
    must(len(doc['phases'])==4 and all(r['stages']==116 for r in doc['phases']),'player loop')
    print('PASS launch blocks, control clocks, object ordering, serialization, response scopes and resets')
    print('workers',[(k,round(v['fps'],1),round(v['cpu_10k'],2))for k,v in out.items()])
    print('rpc', {k:round(v,1)for k,v in rpc.items()})
    return out,rpc
if __name__=='__main__':
    tests=unittest.TestLoader().loadTestsFromName('test_engine')
    if not unittest.TextTestRunner(verbosity=0).run(tests).wasSuccessful():raise SystemExit(1)
    verify(Path(__file__).resolve().parent)
