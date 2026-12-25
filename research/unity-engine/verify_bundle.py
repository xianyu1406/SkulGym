"""Single entry point for offline verification. Does not start a game or use the GPU."""
from pathlib import Path
import sys,os,subprocess,tempfile,json,hashlib,ast
def must(ok,message):
    if not ok:raise ValueError(message)
def verify():
    home=Path(__file__).resolve().parent
    for p in home.rglob('*.py'):
        ast.parse(p.read_text(encoding='utf-8-sig'),filename=str(p))
    environment={k:v for k,v in os.environ.items()if not k.startswith(('SKUL_','LAB_','PILOT_'))}
    environment.update(PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    def test(*args):
        process=subprocess.run([sys.executable,'-B',*args],cwd=home,env=environment,timeout=120,
                   creationflags=(subprocess.CREATE_NO_WINDOW if os.name=='nt'else 0))
        must(process.returncode==0,'offline check failed '+str(args))
    for args in [('check_initial.py',),('verify_confirmation.py',),('experiment_digest.py',),('phase_pack.py',),('verify_holdout.py',),('epoch_digest.py',),('sampling_contract.py',),('-m','unittest','discover','-q')]:
        test(*args)
    with tempfile.TemporaryDirectory(prefix='skul-review-')as tmp:
        temp=Path(tmp).resolve();html=temp/'report.html'
        test('research_report.py',str(html))
        body=html.read_text(encoding='utf8')
        must('<script'not in body.lower()and '<form'not in body.lower()and body.startswith('<!doctype html>'),'report execution boundary')
        must(body.count('<section>')==body.count('</section>')>4 and body.count('<table>')==body.count('</table>')>3,'report sections')
        sources=json.loads(html.with_suffix('.sources.json').read_bytes())
        must(hashlib.sha256(html.read_bytes()).hexdigest()==sources['report'],'report digest')
        for name,stamp in sources['data'].items():
            must(hashlib.sha256((home/'data'/name).read_bytes()).hexdigest()==stamp,'source digest')
    print('PASS offline measurement bundle')
if __name__=='__main__':verify()
