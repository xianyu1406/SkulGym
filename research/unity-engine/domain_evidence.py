"""Separate schedule compliance from game-state distance.
Independent launches sharing a command tape do not supply independent game seeds.
"""
from engine_run import *
from time_review import Trace,paired
from collections import Counter
import numpy as np

def report(key,tag):
    e=envroot('SKUL_EVIDENCE')
    base=e/'核验'/slug(key)
    protocol=read(e/'work'/(key+'.json'))
    src=read(base/'replay-pairs.json')
    rows=[];sources=[];scores={}
    for p in src['panels']:
        q=Trace(e/'实验'/p['run']/'slot01')
        v=p['baseline']
        sources.append(dict(run=p['run'],ref=p['script'],rate=p['rate'],same_observation=v['first']is None,
             different_fixed=v['groups']['physics']['changed'],delta=v['offsets']['delta']['changed'],global_dt=v['offsets']['globalDt']['changed'],
             rng=v['groups']['random']['changed'],hp=float(q.latest['hp']),damage=float(q.latest['damage']),
             beats=q.num,boundary=q.facts()['checks']['fixed_steps']))
    for case in src['cases']:
        for pair,observed in case['comparisons'].items():
            l,r=pair.split('_');p=observed['groups'];m=observed['offsets']
            row=dict(tape=case['source'],case=protocol['inputs'][case['source']]['case'],pair=pair,contrast=l[0]+r[0],shared=observed['common'],
                   same_visible=observed['first']is None,first=observed['first'],delta_diff=m['delta']['changed'],
                   chrono_diff=m['globalDt']['changed'],physics=p['physics']['changed'],combat=p['combat']['changed'],
                   rng=p['random']['changed'],suggestions=m['proposed']['changed'],end_changes=[k for k,v in observed['end'].items()if not v])
            rows.append(row)
        subset=[v for v in rows if v['tape']==case['source']]
        stats={}
        for key2 in ('aa','bb','ab'):
            pairs=[v for v in subset if v['contrast']==key2]
            stats[key2]=dict(pairs=len(pairs),all_visible_equal=sum(r['same_visible']for r in pairs),
                      same_timing=sum(not(r['delta_diff']or r['chrono_diff']or r['physics'])for r in pairs),
                      suggestions_equal=sum(r['suggestions']==0 for r in pairs))
        print(case['source'],round(case['ratio'],2),[(k,x['all_visible_equal'],x['same_timing'],x['suggestions_equal'])for k,x in stats.items()])
        scores[case['source']]=dict(speed=case['ratio'],comparisons=stats)
    must(len(rows)==6*len(scores)and len(sources)==4*len(scores),'full review')
    save(e/'核验'/(slug(tag)+'.json'),dict(rows=rows,inputs=sources,score=scores,digest=sha(base/'replay-pairs.json'),method=sha(Path(__file__))))
    print('PASS',len(rows),'pairs; scheduled timing matched',sum(not(r['delta_diff']or r['chrono_diff']or r['physics'])for r in rows))
if __name__=='__main__':report(*sys.argv[1:3])
