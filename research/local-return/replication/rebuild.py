"""Reconstruct the paired training experiments from self-contained numerical packets.
Pass --refit to refit both candidate heads and two sample controls,
or --all for every filtering and schedule fit. No game, no network, no live control.
"""
from learning import *
from training_order import schedule
from zipfile import ZipFile
import tempfile,platform,math,argparse,json,hashlib,sys,gzip
from pathlib import Path
from collections import Counter
def check(test,note):
    if not test:raise RuntimeError(note)
def replay(d,mode='check',shards=None):
    if not __debug__:raise RuntimeError('Python -O would disable input checks')
    root=d.parent if shards is None else shards
    spec=load_json(d/'manifest.json');tr=load_json(d/'fit01/trained.json');cfg=load_json(d/'fit_protocol.json')
    ledger=load_json(d/'fit01/matrix.json')
    original=d/'original.json';model=unpack(original)
    src=load_json(d/'source.json')
    check(sha(d/'learning.py')==src['kernel']and sha(d/'training_order.py')==src['schedule'],'source version')
    check(cfg['source']==tr['original']==sha(original) and src['sources']['nn_fit']['program']==tr['program'],'initial model or code')
    check(sha(d/'fit_protocol.json')==tr['precommit'],'protocol')
    cutoff=load_json(d/'filter_protocol.json')
    audit=load_json(d/'training_composition.json')
    prior=load_json(d/'failure.json');ordr=load_json(d/'ordered.json')
    check(sha(d/'training_composition.json')==cutoff['composition'] and prior['protocol']==sha(d/'filter_protocol.json'),'selection scheme')
    check(ordr['protocol']==sha(d/'order_protocol.json'),'order protocol')
    for segment,expected in spec['shards'].items():
        check(Path(segment).name==segment,'shard reference')
        item=root/(segment+'.zip')
        check(sha(item)==expected,'shard '+segment)
    total=spec['keep'];units=spec['samples'];count=Counter(q['seed']for q in units)
    check(len(units)==41 and len(count)==14 and total==tr['rows']==718828,'scope')
    full=mode in ('refit','all')
    if full:
        blocks=[np.empty((total,n),'f4') for n in (64,4,4,1)]
        flag=np.empty((total,3),'<i8')
    start=time.perf_counter();cpu=time.process_time()
    with tempfile.TemporaryDirectory() as work:
        work=Path(work);cursor=0;actual=0
        for i,(r,note,cond)in enumerate(zip(units,ledger,audit['sessions'],strict=True)):
            seg=r['segment']
            check(seg in spec['shards']and r['member']=='r%03d.f32.gz'%(i+1),'mapping')
            with ZipFile(root/(seg+'.zip'))as z:raw=z.read(seg+'/'+r['member'])
            check(hashlib.sha256(raw).hexdigest()==r['source'],'input hash')
            data=work/r['member'];data.write_bytes(raw);a=getmatrix(data)
            x,y,v,m=extract(a,int(52000/math.sqrt(count[r['seed']])),r['seed']+i)
            p=forward(x,model)[0];u=weights(x,m,p).reshape(-1,1)
            check(r['trace']==note['trace']==cond['trace'] and r['seed']==note['seed']==cond['seed'],'identity')
            check(r['size']==len(x)==note['n']and r['hits']==int(y[:,1].sum())==note['positive'],'labels')
            for array,k in zip([x,y,v,u],['x','y','mask','value'],strict=True):
                check(digest(array)==note[k],f'row {i} {k} differs, compare float32 libraries and CPU settings')
            t=np.searchsorted(a[:,47],m[:,0]);b=np.maximum(0,t-200)
            quiet=(t>=200)&(a[b,48]==a[t,48])&(a[t,47]-a[b,47]==600)&(a[t,46]-a[b,46]<.01)
            check(int(quiet.sum())==cond['quiet'],'quiet count')
            if full:
                sl=slice(cursor,cursor+len(x))
                for target,component in zip(blocks,[x,y,v,u],strict=True):target[sl]=component
                flag[sl,0]=r['seed'];flag[sl,1]=int(cond['status']=='stalled');flag[sl,2]=quiet
            cursor+=len(x);actual+=int(y[:,1].sum())
        check(cursor==total,'row count')
        print('PASS 41 raw tapes, 14 seeds,',total,'training rows,',actual,'labels, all four digests per tape',flush=True)
        steps=nfit=0
        if full:
            for target in tr['results']:
                k=target['name'];check(k in ('uniform','opportunity'),'candidate name')
                obj=fine_tune(k,blocks,cfg,work,original)
                check(obj['updates']==target['updates']and obj['sha256']==target['sha256']==sha(d/'fit01'/(k+'.json')),'fitted bytes '+k)
                print('PASS refit',k,obj['updates'],obj['sha256'],flush=True)
                steps+=obj['updates'];nfit+=1
            data=np.column_stack(blocks[:3]);del blocks
            def verify(net,name,digest):
                check(Path(name).name==name,'relative model')
                path=work/name;export(path,net)
                check(sha(path)==digest,'fit mismatch '+name)
            for item in prior['models']:
                seed=item['seed'];arm=item['policy']
                if mode!='all'and (seed!=cutoff['seeds'][0]or arm not in ['mix','drop_local_quiet']):continue
                rebuilt,net=one(arm,seed,data,flag,cutoff)
                check(all(rebuilt[k]==item[k]for k in ('initial','selected','n','quiet','updates')),'historical fit')
                verify(net,item['model'],item['sha'])
                steps+=item['updates'];nfit+=1
                print('PASS selection',arm,seed,flush=True)
            # The first schedule sanity check duplicates two historical fits.
            for draw in ordr['selection']:
                seed=draw['init_seed'];rows,details=schedule(flag[:,2]==0,cutoff['n'],seed+2)
                check(all(details[k]==draw[k]for k in details),'order or filter identity')
                if mode=='all'and not draw['sanity']:
                    for obj in draw['fits']:
                        net,updates=fit_schedule(rows[obj['role']],seed,data,cutoff)
                        check(updates==obj['steps'],'steps')
                        verify(net,obj['model'],obj['digest'])
                        nfit+=1;steps+=updates
                    print('PASS ordered refits',seed,len(draw['fits']),flush=True)
            check(nfit==(62 if mode=='all'else 4),'fit count')
    summary=dict(py=platform.python_version(),numpy=np.__version__,mode=mode,units=len(units),rows=cursor,
          positives=actual,exact_models=nfit,updates=steps,wall=time.perf_counter()-start,cpu=time.process_time()-cpu)
    print('PASS offline rebuild',json.dumps(summary),flush=True)
    return summary
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--shards',type=Path)
    g=ap.add_mutually_exclusive_group();g.add_argument('--all',action='store_true');g.add_argument('--refit',action='store_true')
    args=ap.parse_args()
    replay(Path(__file__).resolve().parent,'all'if args.all else 'refit'if args.refit else'check',args.shards)
