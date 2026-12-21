"""Check the exact overlay, five intervention masks and offline fixtures."""
from pathlib import Path
import json,sys,hashlib,subprocess,tempfile,shutil
d=Path(__file__).resolve().parent
read=lambda f:json.loads(f.read_bytes())
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
spec=read(d/'overlay.json')
for rel,h in spec['keys'].items():
    if rel=='bin/SkulGym.dll':continue
    src=d/'stage9a' if rel in spec['overlay']else d.parent/'baseline'
    assert sha(src/rel)==h,rel
prior=read(d/'activation/回读.json')
assert len(prior)==9
assert sum(v['metric']['frames']for v in prior)==198000
for case in prior:
    row=case['metric']
    keys=['Risk','Forecast','Guard','Impact','Transit']
    assert row['press_samples']==row['press_match']==21999
    assert all(bool(row['layers'][k]['calls'])==bool(row['enabled']&(1<<i))for i,k in enumerate(keys))
for f in ['nn_test_trace.py','contrasts.py']:
    subprocess.run([sys.executable,'-B',f],cwd=d,check=True)
from precision import sanity
sanity()
print('PASS served overlay',len(spec['overlay']),'paths and 9 live activation checks')
