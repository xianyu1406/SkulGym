"""Repeat one complete matched training draw in a temporary directory.
Supply the parent folder containing the four compressed training shards.
"""
from risk_selection import fit,load,sha,require
from pathlib import Path
import sys,time,tempfile,json
def verify(shards,index=0):
    d=Path(__file__).resolve().parent;t=time.perf_counter();cpu=time.process_time()
    source=d/'paired01';seed=load(d/'risk_selection.json')['draws'][index]
    target=[q for q in load(source/'trained.json')['fits'] if q['seed']==seed]
    require(0<=index<12 and len(target)==3,'training reference')
    with tempfile.TemporaryDirectory()as temp:
        here=Path(temp)/'result'
        fit(d,shards,here,index)
        compare=load(here/'trained.json')
        require(sha(here/'population.json')==sha(source/'population.json'),'training inputs')
        for old,fresh in zip(target,compare['fits'],strict=True):
            require(all(old[s]==fresh[s] for s in ('seed','arm','positive','steps','selection','positions','parameters')),'matched training')
            require(sha(here/str(seed)/fresh['arm']/'uniform.json')==old['parameters'],'refit exactness')
    return dict(seed=seed,fits=3,parameters={q['arm']:q['parameters']for q in target},wall=time.perf_counter()-t,cpu=time.process_time()-cpu)
if __name__=='__main__':
    if len(sys.argv)not in (2,3):raise SystemExit('python -B replay_draw.py SHARD_DIRECTORY [0-11]')
    print('PASS distinct selection replay',json.dumps(verify(Path(sys.argv[1]).resolve(),int(sys.argv[2])if len(sys.argv)>2 else 0)))
