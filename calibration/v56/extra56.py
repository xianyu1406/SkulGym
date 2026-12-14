"""All unassigned new seeds from the three held-out families, for a separate paired chain."""
from allocation56 import *
def additional():
    pool=cases(SURVEYS)
    allot=design()
    taken={z for rows in allot.values()for z,m in rows}
    names=sorted({name for seed,name in allot['blind']})
    remaining=[(seed,name) for name in names for seed in pool[name] if seed not in taken]
    assert len(remaining)>=10
    return plan(remaining,['A',read(CFG/'winner.json')['candidate']],561047,2)

def seal():
    if any((OUT/v/'session.json').exists()for v in ('blind','chain','novelchain')):raise RuntimeError('late registration')
    register('novelchain',additional(),dict(reason='Disjoint second chain cohort: start from held-out families rather than the known pool. All remaining ingress-only seeds; no single-room or first-chain labels available. Same arms and hard thresholds. Report separately.',
            condition=read(OUT/'chain-lock.json')['protocol']['purpose']),[OUT/'chain-lock.json',PKG/'extra56.py',PKG/'score56.py'])
if __name__=='__main__':seal()
