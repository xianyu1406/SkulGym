"""Reusable, game-independent paired categorical and 2x2 factorial analysis.
Python 3.11+. A single row is an independent starting condition x treatment, never a frame.
"""
from statistics import mean,median,variance,NormalDist
from math import comb,ceil,sqrt,isfinite
import json,random,collections,itertools
from rep_metrics import ci,wilson

TREATMENTS=['base','joint','weights','gate','no-neural','risk-out','forecast-out','guard-out','impact-out','transit-out','classical']
DROPS=['risk-out','forecast-out','guard-out','impact-out','transit-out']
CELLS=['base','weights','gate','joint']

def exact(plus,minus):
    discordant=plus+minus
    if not discordant:return 1.
    return min(1.,(2*sum(comb(discordant,i)for i in range(1+min(plus,minus))))/(1<<discordant))
def holm(p):
    names=sorted(p,key=p.get);ans={};m=0.
    for j,k in enumerate(names):
        if not(0<=p[k]<=1):raise ValueError('invalid probability')
        m=max(m,min(1.,(len(p)-j)*p[k]));ans[k]=m
    return ans
def effect(d,seed=6220):
    if not d:return dict(n=0,mean=None,median=None,interval=None,variance=None,normal_n=None)
    if not all(isfinite(t)for t in d):raise ValueError('bad effect')
    v=variance(d)if len(d)>1 else None
    z=NormalDist().inv_cdf(.975)+NormalDist().inv_cdf(.8)
    return dict(n=len(d),mean=mean(d),median=median(d),interval=ci(d,seed),variance=v,
                normal_n=ceil(z*z*v/.01)if v is not None and v>0 else None)
def binary(diff):
    if not all(x in (-1,0,1)for x in diff):raise ValueError('signed binary difference')
    if not diff:return None
    p,m=diff.count(1),diff.count(-1)
    return dict(**effect(diff,490173),plus=p,minus=m,discordance=(p+m)/len(diff),
         discordance_ci=wilson(p+m,len(diff)),exact=exact(p,m))
def paired(by_key,a,b):
    eligible=[(r[a],r[b])for j,r in sorted(by_key.items())if a in r and b in r]
    # Contrast is the FIRST named condition minus the second.
    if not eligible:return None
    joint=[x for x in eligible if x[0]['win']and x[1]['win']]
    diff=[int(u['win'])-int(v['win'])for u,v in eligible]
    wins=binary(diff)
    def subtract(rows,k):
        return effect([x[k]-y[k]for x,y in rows if x.get(k)is not None and y.get(k)is not None])
    return dict(arm=a,reference=b,win=wins,both=len(joint),neither=len(diff)-len(joint)-wins['plus']-wins['minus'],
        levels=subtract(eligible,'bosses'),common_seconds=subtract(joint,'play_seconds'),
        combined_rate=subtract(eligible,'harm_min'),dps=subtract(eligible,'output_min'),
        action=subtract(eligible,'attempted_share'),shield=subtract(eligible,'dash_rate'),
        gross_joint=subtract(joint,'taken'),clock50=binary([int(u['win']and u['play_seconds']<=3000)
                    -int(v['win']and v['play_seconds']<=3000)for u,v in eligible]))
def factorial(roster,field):
    y=[[r[k][field]for k in CELLS]for k0,r in sorted(roster.items())if all(k in r and r[k].get(field)is not None for k in CELLS)]
    # Within the same starting condition. Cell order B/W/G/J.
    deltas=dict(weight=[((w-b)+(j-g))*.5 for b,w,g,j in y],
        mechanism=[((g-b)+(j-w))*.5 for b,w,g,j in y],
        interaction=[j-w-g+b for b,w,g,j in y],
        all_changes=[j-b for b,w,g,j in y],
        weight_alone=[w-b for b,w,g,j in y],weight_under_gate=[j-g for b,w,g,j in y],
        gate_alone=[g-b for b,w,g,j in y],gate_under_weight=[j-w for b,w,g,j in y])
    for i in range(len(y)):
        assert abs(deltas['weight'][i]+deltas['mechanism'][i]-deltas['all_changes'][i])<1e-7
        assert abs(deltas['weight_under_gate'][i]-deltas['weight_alone'][i]-deltas['interaction'][i])<1e-7
    # Identical bootstrap resamples across contrasts preserve within-seed covariance.
    return {k:effect(v,672109)for k,v in deltas.items()}
def group(rows):
    out={};units={};scenarios={};seen={}
    for r in rows:
        arm=r['cell'];i=r['case']
        if arm not in TREATMENTS or arm in out.setdefault(i,{}):raise ValueError('bad or repeated cell')
        if not r['verified']or r['status']not in ('victory','death','stalled','limit'):raise ValueError('unverified outcome')
        if r['win']!=(r['status']=='victory'):raise ValueError('win coding')
        if units.setdefault(i,r['seed'])!=r['seed'] or seen.setdefault(r['seed'],i)!=i:raise ValueError('seed changed or repeated')
        if scenarios.setdefault(i,r['scenario'])!=r['scenario']:raise ValueError('different initial state')
        out[i][arm]=r
    if len(set(scenarios.values()))!=len(scenarios):raise ValueError('duplicate scenario')
    return out
def calculate(rows):
    out=group(rows)
    keys=['win','harm_min','output_min','attempted_share','dash_rate','bosses']
    drop={k:paired(out,'base',k)for k in DROPS}
    if all(drop.values()):
        adjusted=holm({k:r['win']['exact']for k,r in drop.items()})
        for k,q in drop.items():q['win']['holm']=adjusted[k]
    return dict(confirmed=len(rows),distinct=len(out),all_complete=sum(len(v)==len(TREATMENTS)for v in out.values()),
       primary=paired(out,'joint','base'),factorial={f:factorial(out,f)for f in keys},drop=drop,
       all_neural=paired(out,'base','no-neural'),empirical=paired(out,'no-neural','classical'),
       cell_counts=dict(collections.Counter(x['cell']for x in rows)))
def tests():
    for bits in itertools.product((0,1),repeat=4):
        r=dict(zip(CELLS,bits));m=factorial({'case1':{k:dict(win=v)for k,v in r.items()}},'win')
        assert m['interaction']['mean']==bits[0]-bits[1]-bits[2]+bits[3]
        assert m['weight']['mean']+m['mechanism']['mean']==bits[3]-bits[0]
    assert exact(0,0)==1 and exact(5,7)==0.7744140625 and exact(24,0)==2**(-23)
    assert holm({'a':.01,'b':.02,'c':.03})=={'a':.03,'b':.04,'c':.04}
    row=dict(case='one',scenario='origin1',seed=17,cell='base',verified=True,status='death',win=False)
    for bad in ([row,row],[row,dict(row,cell='joint',scenario='other')],[row,dict(row,case='other')],[dict(row,verified=False)]):
        try:group(bad)
        except ValueError:continue
        raise ValueError('expected refusal')
    assert binary([0]*12)['interval']is None
    print('PASS 16 factorial outcome patterns, paired tests and integrity checks')
if __name__=='__main__':tests()
