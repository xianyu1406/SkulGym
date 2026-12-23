"""Re-audit released controls across processes without dropping rejected branches."""
from branch_review import phase,read_trial,IDMap,check_pair
from engine_run import envroot,slug,read,save,sha,must
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
import itertools,sys,statistics

def view(folder,seq,n):
    name=folder/('meter-%03d'%seq)
    header=name.with_suffix('.layout').read_text(encoding='utf-8-sig').splitlines()[0].split()
    raw=np.fromfile(name.with_suffix('.f64'),'<f8').reshape(-1,len(header))
    must(len(raw)==n,'accepted duration')
    def get(k):return raw[:,header.index(k)]
    must(np.all(get('tick')==np.arange(n))and np.all(get('unityNext')==get('unity')+1),'tick loss')
    must(np.all(get('sampled')==262143)and np.all(get('mask')==get('held'))and not np.any(get('readerr')),'invalid readback')
    keys='room mask held sampled pressed released roomNext delta fixedDt speed px py vx vy hp hpmax floor damage taken kills bosses gold bone seed randomA randomB randomC randomD'.split()
    data={k:get(k)for k in keys}
    data['physics']=get('fixedNext')-get('fixed')
    data['binding']=get('bind')-get('unity')
    must(all(np.isfinite(v).all()for v in data.values())and not np.any(data['binding']),'bad channel')
    return data

def pair(left,right):
    a,i,first=left;b,j,second=right
    c=first['prefix'];n=c+first['extra']
    must(second['prefix']==c and second['extra']==first['extra'],'suffix extent')
    m=IDMap();unaligned=Counter();diff=Counter();first_event=None
    for idx,(x,y)in enumerate(zip(phase(a,i,c,n),phase(b,j,c,n),strict=True)):
        if not idx:u=x['unityFrame'];v=y['unityFrame']
        raw,adjusted=check_pair(x,y,m,u,v)
        unaligned.update(raw);diff.update(adjusted)
        if adjusted and first_event is None:first_event=idx
    must(idx==n,'last observation')
    signals=view(a,i,n);other=view(b,j,n)
    changed={k:int(np.count_nonzero(q!=other[k])) for k,q in signals.items()if not np.array_equal(q,other[k])}
    return dict(launches=[a.parent.name,b.parent.name],indices=[i,j],inputs=n,cut=c,fields=diff,raw=unaligned,
                first_event=first_event,channels=changed,exact_under_mapping=not changed and not diff)

def main(out,warm,cold):
    e=envroot('SKUL_EVIDENCE');work=e/'核验';counts=defaultdict(list);arms=defaultdict(list)
    groups={}
    for key in [warm,cold]:
        proof=work/slug(key)/'replay.json';x=read(proof)['cases'];groups[key]=sha(proof)
        for tag,rows in itertools.groupby(x,key=lambda r:r['run']):
            folder=e/'实验'/slug(tag);rig=list(rows)
            must(rig==read_trial(folder),'original release receipt')
            spec=read(folder/'manifest.json')
            for i,row in enumerate(rig):
                if row['trial']!='anchor':counts[(row['process'],row['case'])].append(row)
                if row['eligible']:
                    sig=sha(folder/'slot01'/('e%03d'%i)/'requested.bin')
                    must(sig==spec['arms'][i]['sha'],'receipt')
                    arms[(row['case'],sig)].append((folder/'slot01',i,row))
    output=[];metrics=[]
    for (p,c),records in counts.items():
        hits=sum(v['eligible']for v in records)
        stats=dict(process=p,case=c,n=len(records),accepted=hits,suffixes=sum(v['extra']for v in records),
          median_to_release_or_refusal=statistics.median(v['process_to_gate']for v in records),
          median_reset=statistics.median(v['reset']for v in records),median_review=statistics.median(v['check']for v in records))
        metrics.append(stats);print(stats)
    for (case,digest),tests in arms.items():
        for x,y in itertools.combinations(tests,2):
            res=pair(x,y);res.update(case=case,script=digest,arms=[x[2]['arm'],y[2]['arm']])
            output.append(res);print(case,res['arms'],res['exact_under_mapping'],res['first_event'],list(res['channels']))
    save(work/(slug(out)+'.json'),dict(eligible_same_inputs=output,non_reference=metrics,
       groups=groups,script=sha(Path(__file__)),note='All controls with equal requested input tapes that passed the prefix check. Pairs sharing a launch are dependent. Relative clocks and ID mapping use the original strict gate.'))
    print('PASS compared eligible branches',len(output))
if __name__=='__main__':main(*sys.argv[1:4])
