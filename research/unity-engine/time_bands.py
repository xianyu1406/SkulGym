"""Portable paired-time contrast with complementary exposure. Standard library.
Period-level arithmetic verifies elapsed work, not independence or causality.
"""
import json,math,statistics,sys
from pathlib import Path

def need(x,why):
    if not x:raise ValueError(why)
def balanced(series,block):
    need(type(block)is int and block>0 and len(series)>=2 and len(series)%2==0,'periods')
    deltas=[];base=[];new=[];count=[0,0];first=None
    for i,data in enumerate(series):
        index,mode,n,elapsed1,elapsed2=data
        need(i==index and type(mode)is int and mode in (0,1)and n==block,'matched exposure')
        if first is None:first=mode
        need(mode==((i^(i//2))&1)^first,'unbalanced intervention')
        need(all(type(q)in (float,int)and math.isfinite(q)and q>0 for q in (elapsed1,elapsed2)),'period duration')
        a,b=(elapsed1,elapsed2)if mode==0 else(elapsed2,elapsed1)
        count[mode]+=n;base.append(a);new.append(b);deltas.append((a-b)/n)
    need(count[0]==count[1],'balance')
    n=sum(count)
    return dict(n=n,periods=len(series),base_us=sum(base)/n,on_us=sum(new)/n,rate_ratio=sum(base)/sum(new),
            faster=sum(t>0 for t in deltas),median_block_us=statistics.median(deltas))
def verify(path):
    q=json.loads(Path(path).read_bytes());seen=set();need(q['schema']=='balanced-intervals/1','schema')
    for a in q['pairs']:
        need(a['match']and a['eligible']==sum(a['omitted'])and a['eligible']>0,'role coverage')
        need(len(a['proof'])==2 and len(a['omitted'])==2 and not seen.intersection(a['proof'])and a['proof'][0]!=a['proof'][1],'repeat')
        seen.update(a['proof']);v=balanced(a['periods'],q['size'])
        need(a['expected']==v,'changed totals')
        print(a['scene'],v['n'],v['periods'],round(v['rate_ratio'],5),v['faster'])
    need(len(q['pairs'])>0,'no pairs')
    return q

def export(name,target):
    from engine_run import read,sha,save,envroot
    from evidence import Trace
    from band_review import assignments
    e=envroot('SKUL_EVIDENCE');ledger=e/'核验'/(name+'_report.json');evidence=e/'核验'/(name+'_bands.json')
    v=read(ledger);w=read(evidence);need(sha(ledger)==w['study']and v['approved_for_comparison'],'checks')
    pairs=[];stride=120
    for i,x in enumerate(w['pairs']):
        u,z=v['runs'][i*2:i*2+2]
        a,b=(Trace(e/'实验'/r['label']/'slot01')for r in (u,z))
        flag=int(u['signature']['flags']['LAB_PRESENT_PATH'][-1])
        need(u['profile']==z['profile']==x['case'] and flag+int(z['signature']['flags']['LAB_PRESENT_PATH'][-1])==1,'paired')
        mask=assignments(a.num,flag,stride)
        periods=[[k,int(mask[k*stride]),stride,float(aa.sum()),float(bb.sum())]
             for k,(aa,bb)in enumerate(zip(a('total').reshape(-1,stride),b('total').reshape(-1,stride)))]
        actual=balanced(periods,stride);expect=x['timing']
        need(x['qualified']and x['coverage_equal']and a.num==b.num==actual['n']==expect['exposures']and
             math.isclose(actual['rate_ratio'],1+expect['gain'])and actual['faster']==expect['net_faster'],'source ratio')
        pairs.append(dict(scene=x['case'],match=True,periods=periods,expected=actual,proof=[u['sha'],z['sha']],
           omitted=[r['skipped']for r in x['samples']],eligible=x['samples'][0]['coverage']['allowed']))
    save(target,dict(schema='balanced-intervals/1',source=sha(evidence),size=stride,pairs=pairs))
if __name__=='__main__':verify(sys.argv[1])
