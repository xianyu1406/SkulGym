"""Stand-alone verification of a local risk validation pack. Standard library only.
No game, training data, resource requests, or execution hooks. Uses per-seed
metrics so the many ticks in one episode are not treated as independent games.
"""
import gzip,struct,json,hashlib,math,random,sys,csv
from collections import defaultdict
from statistics import mean,median
from pathlib import Path
def require(test,msg):
    if not test:raise ValueError(msg)
def f32(x):return struct.unpack('<f',struct.pack('<f',x))[0]
def load(path):return json.loads(path.read_bytes())
def bytes_hash(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def risk(first):
    by=defaultdict(list);pattern=struct.Struct('<26f')
    with gzip.open(first,'rb')as f:
        while True:
            line=f.read(pattern.size)
            if not line:break
            require(len(line)==pattern.size,'partial window')
            a=pattern.unpack(line)
            require(all(math.isfinite(x) for x in a),'nonfinite observation')
            case='s%03d'%int(a[0])
            require(a[0]==int(a[0])and a[1]==int(a[1])and a[1]>=0 and (not by[case]or a[1]>by[case][-1][0]),'frame order')
            require(all(0<=k<=1 for k in a[14:])and a[10]>0 and a[3]in(0,1),'probability')
            by[case].append((int(a[1]),int(a[3]),a[10],a[11],a[12],a[13],a[15],a[19],a[23]))
    return by
def price_check(root):
    study=load(root/'gate_protocol.json');data=load(root/'cost_choice.json')
    rows=[r for r in data['rows']if r['n']>0]
    shares=[mean(v['counts'][i]/v['n']for v in rows)for i,_ in enumerate(study['grid'])]if rows else [None]*len(study['grid'])
    for q,p in zip(shares,data['rates'],strict=True):
        require((q is None and p is None)or abs(q-p)<1e-10,'price shares')
    candidates=[m for i,m in enumerate(study['grid'])if len(rows)>=12 and shares[i]<=study['target']]
    require(data['scale']==max(candidates or [1.0]),'price rule')
    return data['scale']
def reproduce(folder,half=False):
    table=load(folder/'individual.json');truth=load(folder/'summary.json')
    by=risk(folder/'validation.f32.gz');arms=['original','uniform','opportunity']
    totals=defaultdict(list);cross=defaultdict(int);rows=[]
    for entry in table:
        key=entry['case'];data=by.get(key,[])
        require(len(data)==entry['kept']and sum(v[1]for v in data)==entry['positive'],'events')
        if not data:continue
        case={'case':key,'n':len(data),'hurt':entry['positive']}
        for i,name in enumerate(arms):
            nll=[];square=[];weight=[];switched=lo=hi=0
            for f,y,u,q,legacy,ready,a,b,c in data:
                p=[a,b,c][i]
                nll.append(-math.log(min(1,max(1e-7,p if y else 1-p))))
                weight.append(u);square.append((p-y)**2)
                mixed=f32(f32(f32(.2)*legacy)+f32(f32(.8)*p))
                if i==0:require(abs(q-mixed)<.00002,'blend')
                else:
                    left=(q>=f32(.085))!=(mixed>=f32(.085))
                    right=(q>f32(.17))!=(mixed>f32(.17))
                    lo+=int(left);hi+=int(right);switched+=int(left or right)
            if i:
                require(entry['cross'][name]==dict(either=switched,cut85=lo,cut170=hi),'condition shifts')
            obj=entry['forecasts'][name]['all']
            new=dict(nll=mean(nll),brier=mean(square),weighted_nll=math.fsum(m*s for m,s in zip(nll,weight))/math.fsum(weight))
            for label,value in new.items():
                require(math.isclose(obj[label],value,abs_tol=.0000001,rel_tol=1e-6),name+'/'+label)
                case[name+'_'+label]=value
            totals[name].append(new);cross[name]+=switched
        rows.append(case)
    check={name:{k:mean(r[k]for r in v) for k in ['nll','brier','weighted_nll']}for name,v in totals.items()}
    for arm,d in check.items():
        for k,z in d.items():require(abs(z-truth['curves']['all'][arm][k])<1e-7,'aggregate')
    for arm in arms[1:]:
        require(cross[arm]==truth['crosses'][arm]['threshold'],'threshold shift')
        dif=[r[arm+'_weighted_nll']-r['original_weighted_nll'] for r in rows]
        rng=random.Random(170332)
        values=sorted(math.fsum(rng.choices(dif,k=len(dif)))/len(dif) for _ in range(10000))
        expected=truth['curves']['all'][arm]['weighted_nll_contrast']['interval']
        require(max(abs(b-a)for b,a in zip([values[249],values[9749]],expected))<1e-7,'bootstrap')
    winner=min(arms[1:],key=lambda k:check[k]['weighted_nll'])
    require(truth['selected']==winner,'ranking')
    if not half:
        locks=load(folder/'selection.json')
        require(len(table)==24 and locks['chosen']==winner and locks['n']==len(rows),'validation size')
        require(locks['scores']==bytes_hash(folder/'summary.json')and locks['inputs']==bytes_hash(folder/'individual.json')and locks['raw']==bytes_hash(folder/'validation.f32.gz'),'freeze')
        require(bytes_hash(folder/(winner+'.json'))==locks['weights'],'selected parameters')
        print('gate price multiplier',price_check(folder))
    print('PASS independent 9-frame metric and interval reconstruction',len(rows),sum(k['n']for k in rows),winner)
    return rows
if __name__=='__main__':reproduce(Path(__file__).resolve().parent)
