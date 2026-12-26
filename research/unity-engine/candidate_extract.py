"""Aggregate measurements only. Do not export raw actions, profiles, inventory, seeds or logs."""
from engine_run import *
from candidate_example import FIELDS,evaluate

def same(r,local):
    mapping=dict(rate='rate',opportunities='combat',including_start='inclusive',opportunities_including_start='combat_inclusive',
         cpu10k='cpu',peak_mib='private',max_planner_ms='max_core',p99_ms='p99')
    deltas=[]
    for key,values in r['paired'].items():
        expected=local['all_blocks'][key]['metrics']
        for k,g in values.items():
            t=expected.get(mapping[k])
            if g is None:must(not t or t['registered']is None,'unexplained absent ratio');continue
            y=[t['registered']['estimate'],*t['enumerated']['interval']]
            deltas.extend(abs(v-w)for v,w in zip(g,y,strict=True))
    must(deltas and max(deltas)<1e-12,'mismatched aggregate')
    return dict(numbers=len(deltas),max_error=max(deltas))
def create(key,path):
    e=envroot('SKUL_EVIDENCE');p=e/'核验'/(slug(key)+'.json');x=read(p)
    blocks=[]
    for _,episodes in sorted(x['cases'].items()):
        block={}
        for episode in episodes:
            r=episode['rates']
            values=[episode['n'],episode['eligible'],episode['active'],episode['total'],r['cpu'],r['private'],
                    r.get('max_core'),r['p99']/1000 if 'p99'in r else None,int(episode['terminal']=='death')]
            block.setdefault(episode['role'],[]).append(values)
        blocks.append(block)
    doc=dict(schema=FIELDS,blocks=blocks,origin_digest=sha(p),exporter=sha(Path(__file__)),
       scope='Six new starting conditions. Two independent launches per arm. Control counts and operator times only. The 38,400-control cap is not a complete playthrough. Null entries mean no measured channel. Bootstrap enumerates all ordered resamples of the six origins.')
    check=same(evaluate(json.loads(json.dumps(doc))),x)
    save(path,doc)
    print('COUNTED',check)
if __name__=='__main__':create(sys.argv[1],here/'data'/(slug(sys.argv[2])+'.json'))
