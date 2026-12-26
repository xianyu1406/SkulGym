"""Describe physical separation at first observed injury, without assigning a causal mechanism."""
from engine_run import *
from time_review import Trace
from evidence import readrows
from itertools import islice
import numpy as np

def observe(real,removed,i):
    h=180
    def measure(name):
        return np.asarray(real(name)[i:i+h]-removed(name)[i:i+h])
    dx=measure('px');dy=measure('py');distance=np.hypot(dx,dy)
    first=np.flatnonzero(distance!=0)
    hit=np.flatnonzero(removed('taken')[i:i+h]>removed('taken')[i-1])
    contact=int(hit[0]+1)if len(hit)else None
    meta=dict(first_nonzero=int(first[0]+1)if len(first)else None,omitted_injury=contact)
    if contact is not None:
        index=i+contact-1
        def prior(t):
            s=next(islice(readrows(t.witness),index,index+1))
            must(s['frame']==index,'witness alignment')
            return dict(action=s['actionType'],evasion=s['evasion']if s['hasEvasion']else None,
                 invulnerability=s['invulnerability']if s['hasInvulnerability']else None,
                 pre_x=s['x'],pre_y=s['y'],hp=s['hp'],shield=s['shield'])
        meta.update(prior_kept=prior(real),prior_removed=prior(removed),dx_before=float(real('px')[index-1]-removed('px')[index-1]),
            dy_before=float(real('py')[index-1]-removed('py')[index-1]),distance_after=float(distance[contact-1]))
    return meta
def review(effect,curve,output):
    e=envroot('SKUL_EVIDENCE');p=e/'核验'/(slug(effect)+'.json');q=e/'核验'/(slug(curve)+'.json')
    a=read(p);z=read(q);plan=e/'work/dash_replays25.json';v=read(plan);answers={}
    must(z['source']==sha(p)and a['tape_plan']==sha(plan),'sources')
    for case,m in z['cases'].items():
        record=a['cases'][case]
        must(record['windows']['180']['accepted'],'eligible')
        columns={'keep':[],'omit':[]}
        for label in record['context']['runs']:
            t=Trace(e/'实验'/slug(label)/'slot01')
            r=record['rows'][label]
            must(r['source']==sha(t.witness)and r['meter']==sha(t.slot/'meter-000.f64'),'unchanged inputs')
            columns[v['roles'][label]].append(t)
        outcomes=[observe(l,r,record['index'])for l in columns['keep']for r in columns['omit']]
        must(len(outcomes)==4 and all(v==outcomes[0]for v in outcomes)and outcomes[0]['omitted_injury']==m['timings']['omit']['first_harm'],'duplicate consistency')
        answers[case]=outcomes[0]
        print(case,outcomes[0])
    save(e/'核验'/(slug(output)+'.json'),dict(cases=answers,source=[sha(p),sha(q)],program=sha(Path(__file__)),
        scope='Pre-action state for the interval of the first cumulative injury in the branch with the initial dash omitted. An earlier evasion flag does not identify the mechanism at impact. Contacts occur within the interval.'))
if __name__=='__main__':review(*sys.argv[1:4])
