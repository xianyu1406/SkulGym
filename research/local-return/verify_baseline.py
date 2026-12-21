"""Offline verification. No game is invoked."""
from pathlib import Path
import json,hashlib
base=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
reg=json.loads((base/'protocol/original.json').read_bytes())
ref=json.loads((base/'protocol/identity.json').read_bytes())
assert ref['registration']==sha(base/'protocol/original.json')
assert hashlib.sha256(json.dumps(reg['files'],sort_keys=True).encode()).hexdigest()==reg['policy']==ref['program']
for k,v in reg['files'].items():
    key=k.replace(chr(92),'/')
    if key=='bin/SkulGym.dll':
        assert v==ref['plugin']
    else:assert sha(base/'baseline'/key)==v,key
rep=json.loads((base/'protocol/repeat.json').read_bytes())
assert rep['parent']==ref['registration'] and len(set(x['seed']for x in rep['roster']))==12
assert {a['difficulty']for a in rep['roster']}==set(range(-1,11))
assert all(row in reg['cases']for row in rep['roster'])
print('PASS original source and model bytes, registration, and repeat design',reg['policy'])
