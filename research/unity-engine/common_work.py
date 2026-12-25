"""Retrospective matched-prefix and first-hit interval sensitivity for the two closed panels.
No missing horizon is imputed. A prefix is matched on control count, never on later reward.
"""
from engine_run import *
from block_review import interval,seed_bootstrap
from decision_pass import strict_int,expose
from live_budget import bracket
from collections import defaultdict
import gzip,numpy as np
WIDTH=960
def caps(values,width=WIDTH):
    must(values and min(values)>=width and width>0,'insufficient data')
    n=min(values)//width*width
    return n
def sample(h,record,name,arm):
    root=h/'slot01';meta=root/'e000';t=read(meta/'result.json')
    folder=root/'sample-000'if(root/'sample-000').exists()else root
    path=folder/'ledger.bin.gz';schema=read(folder/'planmeta.json');keys=schema['columns'].split()
    must(record['ledger'if 'ledger'in record else'action_journal']==sha(path),'frozen ledger')
    with gzip.open(path,'rb')as f:mat=np.frombuffer(f.read(),'<f4').reshape(-1,len(keys))
    n=t['frames']
    must(len(mat)==n and np.array_equal(mat[:,0],np.arange(n))and n==record.get('n',record.get('frames')),'data')
    live=expose(strict_int(mat[:,keys.index('live')]))
    totals=np.cumsum(live['fighting'])
    many=record['eligibility'if 'eligibility'in record else'exposure']['fighting']['n']
    must(totals[-1]==many,'eligibility')
    file=meta/'batches.json';batches=read(file);prev=0;at0=0.;stops={}
    for i,(last,steps,at,*others)in enumerate(batches):
        must(prev+steps==last and steps==min(WIDTH,n-prev) and at>at0,'batch')
        stops[last]=at;prev=last;at0=at
    must(prev==n,'end of stream')
    f1000=bracket(np.flatnonzero(totals>=1000),batches)
    must(f1000==record.get('milestones',record.get('firsts'))['fight_1000'],'first 1000')
    return dict(arm=arm,tag=name,n=n,counts={k:int(totals[k-1])for k in stops},elapsed=stops,
        active=t['wall'],f1000=f1000,timing=sha(file),ledger=sha(path),terminal=t['terminal'])
def measures(row,limit):
    n=limit if limit else row['n'];v=row['counts'][n];wall=row['elapsed'][n]if limit else row['active']
    return dict(n=n,count=v,hz=n/wall,combat=v/wall,share=v/n,wall=wall)
def complete_interval(ratios):
    if not ratios or any(v is None for v in ratios):return None
    must(len(ratios)<=6 and min(ratios)>0,'small panel only')
    values=np.log(np.array(sorted(ratios),dtype='d'))
    ix=np.indices((len(values),)*len(values),dtype='i1').reshape(len(values),-1)
    dist=np.exp(np.mean(values[ix],axis=0))
    return dict(draws=len(dist),interval=np.quantile(dist,[.025,.975]).tolist())
def contrasts(x,y):
    a=[r['f1000']for r in x];b=[r['f1000']for r in y]
    if any(f is None for f in a+b):return None
    # lower and upper bounds on the difference in mean active time to 1000 combat observations.
    def avg(q,k):return statistics.mean(r[k]for r in q)
    return [avg(a,'lower')-avg(b,'upper'),avg(a,'upper')-avg(b,'lower')]
def review(groups,after,before):
    data={};common=caps([q['n']for rows in groups.values()for q in rows]);effects={};firsts={}
    for case,rows in groups.items():
        a=[r for r in rows if r['arm']==after];b=[r for r in rows if r['arm']==before]
        must(len(a)==len(b)==2,'matched set')
        firsts[case]=contrasts(a,b)
        local=caps([q['n']for q in rows])
        data[case]={}
        for phase,n in [('observed',None),('local',local),('shared',common)]:
            left=[measures(q,n)for q in a];right=[measures(q,n)for q in b]
            results={}
            for k in ['hz','combat','share','count']:
                l=[v[k]for v in left];r=[v[k]for v in right]
                results[k]=dict(delta=statistics.mean(l)-statistics.mean(r),
                   ratio=statistics.geometric_mean(l)/statistics.geometric_mean(r)if min(l+r)>0 else None)
            if results['combat']['ratio']is not None:
                must(math.isclose(results['combat']['ratio'],results['hz']['ratio']*results['share']['ratio'],rel_tol=1.e-9),'rate decomposition')
            data[case][phase]=dict(n=n,results=results,candidate=left,reference=right)
    for phase in ('observed','local','shared'):
        values=[r[phase]for r in data.values()]
        stats={}
        for k in ['hz','combat','share','count']:
            ratios=[v['results'][k]['ratio']for v in values]
            stats[k]=dict(ratio=interval(ratios)if all(q is not None for q in ratios)else None,exact=complete_interval(ratios),
                         zero=sum(t is None for t in ratios),absolute=seed_bootstrap([z['results'][k]['delta']for z in values]))
        for arm in ('candidate','reference'):
            rows=[r for v in values for r in v[arm]]
            w=sum(r['wall']for r in rows)
            stats[arm]=dict(eligible=sum(r['count']for r in rows),hz=sum(r['n']for r in rows)/w,combat=sum(r['count']for r in rows)/w,time=w)
        effects[phase]=stats
    matched=[v for v in firsts.values()if v is not None]
    return dict(by_case=data,contrasts=effects,first_bounds=firsts,common=common,
       first_summary=dict(valid=len(matched),faster=sum(t[1]<0 for t in matched),slower=sum(t[0]>0 for t in matched),
          mean_bounds=[statistics.mean(t[i]for t in matched)for i in (0,1)]if matched else None))
def main(primary,extra,out):
    e=envroot('SKUL_EVIDENCE');records={};analyses={};proof={}
    for key,attr,comp in [(primary,'entries',[('load','stock'),('map','stock'),('map','load')]),(extra,'cases',[('required','map')])]:
        q=e/'核验'/(slug(key)+'.json');observed=read(q);g=observed[attr];groups=defaultdict(list)
        must(len(g)==6,'registered conditions')
        protocol=e/'work'/(slug(key)+'.json');spec=read(protocol)
        must(sha(protocol)==(observed['proof']if attr=='entries'else observed['reference']),'assignment identity')
        ordered=list(dict.fromkeys(row[row.index('--case')+1]for row in spec['jobs']))
        must(set(ordered)==set(g),'all assigned groups')
        for case in ordered:
            single=g[case]
            for row in single:
                name=row.get('name',row.get('identity'));arm=row.get('variant',row.get('arm'))
                groups[case].append(sample(e/'实验'/slug(name),row,name,arm))
        records[key]=groups;proof[key]=sha(q)
        for a,b in comp:
            k=a+'_'+b
            z=analyses[k]=review(groups,a,b)
            y=z['contrasts']['observed']['combat']['ratio']
            expected=observed['all_blocks'][k]['fighting']['result']if attr=='entries'else observed['all_blocks']['paired']['combat_rate']['ratio']
            must(y==expected,'reproduce primary aggregate')
            print(k,z['common'],z['first_summary'])
    save(e/'核验'/(slug(out)+'.json'),dict(inputs=proof,series=records,analyses=analyses,program=sha(Path(__file__)),
         scope='Post hoc sensitivity. Whole observed denominator, common full batch per starting condition, and shortest full batch across the panel. Time to 1000 counts is interval-censored. No action or score outcomes, bootstrap by origin not by frame.'))
if __name__=='__main__':main(*sys.argv[1:4])
