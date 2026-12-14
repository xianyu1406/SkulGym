"""Secondary test for the stricter no-handoff criterion. Never pool with the primary blind panel."""
from allocation56 import *
REFERENCE=('pilot','dev','regress','testseen','safety','blind')
def build_strict():
    seen={entry['map']for p in read(V55/'panels.json') for t in old_trials(p)for entry in [t,*t.get('loads',[])]}
    seen.update(entry['map']for p in REFERENCE for t in trials(p)for entry in [t,*t.get('loads',[])])
    candidates=cases(SURVEYS)
    allowed=[n+'(Clone)'for n in SEARCH if n+'(Clone)'not in seen and len(candidates[n+'(Clone)'])>=5]
    family=allowed[0]
    selected=[(seed,family)for seed in candidates[family][:5]]
    return plan(selected,['A',read(CFG/'winner.json')['candidate']],561590)
if __name__=='__main__':
    rows=build_strict()
    print([(q['expected'],q['seed'])for q in rows])
    register('strict',rows,dict(purpose='Precedence of the recorded SEARCH list. Exclude V55 and V56 pre-chain fighting and handoff loads. First five never-used seeds of first remaining family. Supplemental after blind family exposure audit. No pooling, parameter changes or reselection.',priority=SEARCH),
              [PKG/'strict56.py',PKG/'score56.py',*(OUT/p/'session.json'for p in REFERENCE)])
