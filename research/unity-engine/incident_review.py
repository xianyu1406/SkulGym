"""Report interrupted launch, system counters and the disposition of original evidence."""
from engine_run import *

def check(tag,record):
    e=envroot('SKUL_EVIDENCE');d=e/'实验'/slug(tag)
    launch=read(d/'preflight.json');t=read(d/'safety.json')
    f=d/'resources.jsonl';must(sha(f)==t['resources'],'counter evidence')
    rows=[json.loads(x)for x in f.read_text().splitlines()]
    p=d/'slot01';end=read(p/'exit.json')
    exposure=sum(q.stat().st_size for q in p.glob('*.f64'))+(0 if not(p/'actions.bin').exists()else(p/'actions.bin').stat().st_size)
    marks=('available','free','committed','page_total','page_used','cpu','system_disk','gpu_free')
    q=dict(version=sha(Path(__file__)),study=tag,source=sha(d/'preflight.json'),safety=sha(d/'safety.json'),samples=len(rows),
        bounds=launch['guard'],minimum={k:min(v[k]for v in rows)for k in marks},maximum={k:max(v[k]for v in rows)for k in marks},
        first={k:rows[0][k]for k in marks},last={k:rows[-1][k]for k in marks},
        private_peak=max(z['peak_private']for v in rows for z in v['processes'].values()),bytes_controlled=exposure,
        crossed=sum(1 for v in rows if v['available']<max(launch['guard']['commit'],.09*v['limit'])),
        closed=end['exited']and end['removed']and end['code']==0 and not end['forced'],
        faults=t['faults'],before_input=not any(p.glob('e*/entry.json'))and exposure==0,
        protected=all(t[k]for k in ('save_unchanged','original_binaries_unchanged','no_clients')))
    save(e/'核验'/(slug(record)+'.json'),q)
    print('INCIDENT',tag,q['minimum']['available'],q['private_peak'],q['crossed'],q['before_input'],q['closed'],q['protected'])
if __name__=='__main__':check(*sys.argv[1:3])
