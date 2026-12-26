"""Validate actual five-family inference workload against the frozen per-process stopwatch.
Per-input cumulative times are not individual prediction latencies.
"""
from engine_run import *
from decision_pass import strict_int
from collections import defaultdict
import numpy as np,gzip

ROLES=('Risk','Forecast','Guard','Impact','Transit')
def clock_bound(maximum,events,count):
    # All recorded per-invocation durations are nonnegative. Convert and accumulate
    # in float32, then sum recorded values offline in float64.
    eps=(maximum+2)*2**-24+(count+4)*2**-53
    must(0<eps<.5 and maximum>=0 and count>0 and events>=0,'clock resolution')
    return eps*events/(1-eps)
def validate_pair(visits,elapsed,calls,ticks,frequency):
    must(len(visits)==len(elapsed)>0 and np.all(visits>=0)and np.all(elapsed>=0)
         and np.all(np.isfinite(elapsed))and np.all(elapsed[visits==0]==0.)and type(calls)is int and type(ticks)is int and
         calls==int(visits.sum())and ticks>=0 and frequency>0,'timer coverage')
    actual=ticks*1e6/frequency;estimate=elapsed.sum(dtype='d');count=len(visits)
    discrepancy=abs(actual-estimate)
    error=clock_bound(int(visits.max()),actual,count)
    return dict(ticks=ticks,events=calls,rows=count,active=int(np.count_nonzero(visits)),
        maximum_calls=int(visits.max()),recorded_us=actual,from_frames_us=float(estimate),error_us=float(discrepancy),
        bound=error,within_bound=bool(discrepancy<=error))
def summarize(part):
    if not len(part):return None
    return dict(mean=float(part.mean(dtype='d')),maximum=float(part.max()),
        **dict(zip(['p50','p95','p99'],np.quantile(part,[.5,.95,.99]).tolist())))
def read_record(home):
    h=home/'slot01';ep=h/'e000';m=read(home/'manifest.json');n=read(ep/'result.json')
    must(m['options']['mode']=='auto'and m['options']['slots']==m['options']['repeats']==1,'one closed actor')
    v=read(home/'safety.json')
    must(v['save_unchanged']and v['original_binaries_unchanged']and v['no_clients']and not v['faults'],'safety')
    z=h/'sample-000'if(h/'sample-000').is_dir()else h
    latency=z/'latency.json';header=z/'planmeta.json';raw=z/'ledger.bin.gz'
    q=read(latency);info=read(header);k=info['columns'].split()
    must(q['frames']==n['frames']and len(q['calls'])==len(q['ticks'])==len(ROLES)and len(k)==info['width'],'network categories')
    with gzip.open(raw,'rb')as stream:x=np.frombuffer(stream.read(),'<f4').reshape(-1,len(k))
    must(np.array_equal(x[:,k.index('frame')],np.arange(n['frames'])),'input extent')
    times={};facts={}
    for i,key in enumerate(ROLES):
        counts=strict_int(x[:,k.index('n'+key)])
        usec=x[:,k.index('us'+key)]
        facts[key]=validate_pair(counts,usec,q['calls'][i],q['ticks'][i],info['frequency'])
        times[key]=usec[counts>0].copy()
    return dict(tag=home.name,frames=n['frames'],seconds=n['wall'],families=facts,terminal=n['terminal'],
           ledger=sha(raw),schema=sha(header),aggregate=sha(latency)),times
def combine(rows,values):
    events=sum(r['frames']for r in rows);elapsed=sum(r['seconds']for r in rows);overall={}
    for k in ROLES:
        v=[q['families'][k]for q in rows]
        calls=sum(a['events']for a in v);us=sum(a['recorded_us']for a in v);a=np.concatenate(values[k])
        must(sum(z['active']for z in v)==len(a),'active-input coverage')
        overall[k]=dict(calls=calls,active_inputs=len(a),us_per_call=us/calls if calls else None,us_per_input=us/events,
            occupied=us/elapsed/1e6,maximum_calls=max(z['maximum_calls']for z in v),active_input_us=summarize(a))
    duration=sum(z['occupied']for z in overall.values())
    return dict(frames=events,seconds=elapsed,raw_time_share=duration,
        entries=sum(z['calls']for z in overall.values()),scope=overall,
        precision_flags=[r['tag']for r in rows if any(not f['within_bound']for f in r['families'].values())])
def audit(tag,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(tag)+'.json');s=read(p)
    data=defaultdict(list);parts=defaultdict(lambda:defaultdict(list))
    for cmd in s['jobs']:
        name=cmd[0];role=s['roles'][name]
        r,sets=read_record(e/'实验'/slug(name))
        data[role].append(r)
        for family,q in sets.items():parts[role][family].append(q)
    results={k:combine(v,parts[k])for k,v in data.items()}
    save(e/'核验'/(slug(out)+'.json'),dict(program=sha(Path(__file__)),source=sha(p),samples=data,groups=results,
         scope='Frozen stopwatch windows in live actor code. Per-call average is tick-weighted. Percentiles are total measured network time per active input for that family. Measured intervals include control bookkeeping and distribution conversion where the original actor does so. Different trajectories change the inference mix. No isolated GPU comparison.'))
    for k,v in results.items():print(k,v['frames'],v['entries'],round(v['raw_time_share'],6),v['precision_flags'])
if __name__=='__main__':audit(*sys.argv[1:3])
