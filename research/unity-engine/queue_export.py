"""Release only the elapsed intervals and realized workloads of the complete groups.
Keep the technical interruption separate and count every observed prefix exactly once.
"""
from engine_run import *
from queue_example import interrupted

def collect(source):
    records=source['records'];t=source['interruption'];prefix=t['active_before_exit']
    split=dict(assigned=6,condition=t['role'],reason='resource_hold',clients=[[t['used'],prefix['inputs'],prefix['eligible'],'partial']])
    if source.get('tail'):
        for v in source['tail']['parts']:
            z=v['time'];split['clients'].append([v['ticket'],z['controls'],z['usable'],z['terminal']])
    split['clients'].sort()
    groups=[]
    for row in records:
        must(not row['issues'],'no hidden ineligible entry')
        roles=row['parts'];start=min(t['time']['start']for t in roles)
        intervals=[]
        for item in roles:
            z=item['time']
            intervals.append([z['lane'],z['start']-start,z['stop']-start,z['controls'],z['usable'],z['terminal']])
        groups.append(dict(condition=row['variant'],width=2,wall=row['wall'],intervals=intervals))
    result=interrupted(groups,split)
    for field,key in [('first_order','complete_first'),('two_orders','both_rounds')]:
        if result[field]is None:continue
        by=source[key]
        for k,v in result[field].items():
            new,old=k.split(' / ');base=by[old]['usable_hz']
            must(math.isclose(v['usable_hz'],by[new]['usable_hz']/base,rel_tol=1e-11)if base else v['usable_hz']is None,'agreement with native accounting')
    direct=source['totals']
    for metric,code in [('controls_including_partial','controls'),('observations_including_partial','usable')]:
        must(result['totals'][metric]==direct['valid_'+code]+direct['split_'+code],'split totals')
    return groups,split,result
def export(name,out):
    e=envroot('SKUL_EVIDENCE');f=e/'核验'/(slug(name)+'.json');groups,split,result=collect(read(f))
    path=here/'data/queue-intervals.json'
    payload=dict(groups=groups,split=split,expected=result['totals'],
       format='Complete groups give dispatch seconds plus physical lane, begin and end offsets relative to first activity, actual controls, usable observations and terminal cause. The interrupted group is untimed and lists ticket, controls, observations and status. No seed, absolute time or command tape.')
    if path.exists():must(read(path)==payload,'previous release differs')
    else:save(path,payload)
    save(e/'核验'/(slug(out)+'.json'),dict(source=sha(f),sample=sha(path),reader=sha(here/'queue_example.py'),
        exporter=sha(Path(__file__)),results=result,scope='Multiplicative accounting identity. Correlated factors, no causal attribution.'))
    print(result['totals'],result['first_order'],result['two_orders'])
if __name__=='__main__':export(*sys.argv[1:3])
