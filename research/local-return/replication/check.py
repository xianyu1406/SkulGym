"""Verify every calculation here that needs no private episode-level streams."""
import os,sys,math,subprocess,hashlib,json
from pathlib import Path
from statistics import mean
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
from training_order import effects
from order_report import summarize,np,test
d=Path(__file__).resolve().parent
read=lambda k:json.loads((d/k).read_bytes())
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
def check(flag,reason):
    if not flag:raise ValueError(reason)
def verify():
    check(__debug__,'run without -O')
    overlay=read('../methods/overlay.json')
    prog=read('program.json');selection=read('selection.json');trial=read('test_protocol.json')
    check(prog['precommit']==sha(d/'test_protocol.json')and len(trial['order'])==1100,'design')
    check(len({(a,i)for a,i in trial['order']})==1100 and len(trial['tags'])==11,'assignments')
    check(prog['model']==selection['weights']==sha(d/'stage9b/models/forecast_new.json'),'candidate')
    check(prog['choice']==sha(d/'selection.json')and selection['scores']==sha(d/'validation.json'),'decision')
    for rel,target in prog['keys'].items():
        if rel=='bin/SkulGym.dll':continue
        folder=d/'stage9b' if rel in prog['delta']else d.parent/'methods/stage9a'if rel in overlay['overlay']else d.parent/'baseline'
        check(sha(folder/rel)==target,rel)
    # The original controller's identity function uses Windows separators.
    body=json.dumps({k.replace('/',chr(92)):v for k,v in prog['keys'].items()},sort_keys=True).encode()
    check(hashlib.sha256(body).hexdigest()==prog['program'],'controller')
    loaded=read('activation.json')
    check(loaded['program']==prog['program']and loaded['weights']==selection['weights']and loaded['scale']==prog['scale'],'activation')
    check(all(v['max_error']<.00002 and v['prior_error']>.0001 for v in loaded['results']),'misloaded forecasts')
    for program,where,args in [('test_learning.py',d,[]),('training_order.py',d,[]),('rep_metrics.py',d/'repeat',[]),('rematch.py',d/'repeat',['.'])]:
        subprocess.run([sys.executable,'-B',program,*args],cwd=where,check=True)
    source=read('source.json')
    check(source['kernel']==sha(d/'learning.py')and source['schedule']==sha(d/'training_order.py'),'source identity')
    val=read('episode_losses.json');truth=read('validation.json')
    check(sum(r['n']for r in val)==truth['windows'] and sum(r['events']for r in val)==truth['positives'],'validation size')
    for name in ['original','opportunity','uniform']:
        for metric in ('nll','weighted_nll','brier','ece'):
            value=mean(r['losses'][name][metric]for r in val)
            check(abs(value-truth['curves']['all'][name][metric])<1e-10,'macro loss')
    check(min(('uniform','opportunity'),key=lambda k:truth['curves']['all'][k]['weighted_nll'])==selection['chosen'],'ranking')
    test()
    obs=read('order_observations.json');summary=read('order_effects.json');plan=read('order_protocol.json')
    check([q['case']for q in obs]==summary['cases']and len(obs)==24,'slot ablation')
    check(plan['seeds']==summary['training']and len(plan['seeds'])==12,'fit draws')
    for key in ('nll','brier','predicted'):
        a={k:np.full((12,24),np.nan)for k in 'ACPF'}
        for j,row in enumerate(obs):
            for r in row['metrics']:
                i=plan['seeds'].index(r['seed']);a[r['arm']][i,j]=r[key]
        for term,v in effects(a).items():
            ref=summary['estimates'][key][term];actual=summarize(v,**plan['resampling'])
            for k in ref:check(np.allclose(ref[k],actual[k],rtol=1e-8,atol=1e-12),key+'/'+term+'/'+k)
    print('PASS program, masks, declaration, 24 validation clusters, repeat panel, and 12 x 24 crossed effects.')
if __name__=='__main__':verify()
