"""Retain only block labels, counts, durations and first-hit bounds. No game files or actor inputs."""
from engine_run import *
def extract(tag,name):
    e=envroot('SKUL_EVIDENCE');p=e/'核验'/(slug(tag)+'.json');q=read(p)
    cases={}
    for key in ['map_stock','load_stock','required_map']:
        r=q['analyses'][key]
        data=[]
        for _,spec in sorted(r['by_case'].items()):
            groups={}
            for phase,s in spec.items():
                v={}
                for arm in ['candidate','reference']:
                    v[arm]=[[x['n'],x['count'],x['wall']]for x in s[arm]]
                groups[phase]=v
            data.append(groups)
        cases[key]=dict(cases=data,first_hit_limits=[r['first_bounds'][k]for k in sorted(r['by_case'])])
    m=dict(format=1,measure='ready combat observations per active second',source=sha(p),extractor=sha(Path(__file__)),
       scope='Same six origins reused. Each cell has two starts. Records are [actual controls, ready combat count, seconds]. The two map comparison series are different programs. Time to the 1000th observation is batch-bounded. No terminal success data.',
       groups=cases)
    save(here/'data'/(slug(name)+'.json'),m)
    print('EXTRACTED',len(cases),sha(here/'data'/(name+'.json')))
if __name__=='__main__':extract(*sys.argv[1:3])
