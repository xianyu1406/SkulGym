"""Only anonymized costs, counts, and first-disagreement indices. Does not distribute a game or input sequence."""
import math,json,sys,itertools,statistics
from pathlib import Path

def verify(ok,msg):
    if not ok:raise ValueError(msg)
def mean(xs):
    return statistics.geometric_mean(xs)if xs else None
def measure(q):
    roles=q['order'];cap=q['limit'];runs=q['runs']
    verify(len(runs)==4 and roles in ('ABBA','BAAB')and len({a['receipt']for a in runs})==4,'balanced order')
    verify(all(0<r['frames']<=cap and r['frames']==r['callbacks']and r['off']and r['complete_checks']for r in runs),'updates')
    pairs=list(itertools.combinations(range(4),2))
    verify([[a,b]for a,b in pairs]==[p[:2]for p in q['pairs']],'pairs')
    observed={'A':[],'B':[],'X':[]};strict=True;span=cap
    for a,b,prefix,bad,missing,end in q['pairs']:
        n=min(runs[a]['frames'],runs[b]['frames'])
        verify(cap-n==missing and 0<=bad<=n and 0<=prefix<=n and ((prefix==n)==(bad==0)),'interval')
        strict=strict and n==cap and bad==0 and end
        observed[roles[a]if roles[a]==roles[b]else'X'].append((missing+bad)/cap)
        span=min(span,prefix)
    def effect(m):
        return mean([r[m]for i,r in enumerate(runs)if roles[i]=='B'])/mean([r[m]for i,r in enumerate(runs)if roles[i]=='A'])
    out={'same':strict,'overlap':span,'distances':{k:statistics.fmean(x)for k,x in observed.items()}}
    out['effects']={m:effect(m)for m in ('rate','inclusive','cpu','peak','p99','canvas')}if strict else {}
    if span>=120:
        verify(all(r['prefix']==span for r in runs),'same observations')
        out['effects']['shared']=effect('shared')
    return out
def calculate(rows):
    vals=[measure(r)for r in rows]
    diff=[v['distances']['X']-v['distances']['A']for v in vals]
    both=[v['distances']['X']-(v['distances']['A']+v['distances']['B'])/2 for v in vals]
    effects={k:mean([v['effects'][k]for v in vals if k in v['effects']])for k in ('rate','inclusive','cpu','p99','peak','canvas','shared')}
    return dict(cases=len(rows),all_match=sum(v['same']for v in vals),shared=sum(v['overlap']>=120 for v in vals),
          shared_positions=sum(v['overlap']for v in vals if v['overlap']>=120),effects=effects,
          reference_excess=statistics.fmean(diff),pooled_excess=statistics.fmean(both),
          frames=sum(t['frames']for r in rows for t in r['runs']),attempts=4*len(rows))

def export(name,out):
    from engine_run import envroot,read,save,sha
    from panel_effect import row_times,Trace
    e=envroot('SKUL_EVIDENCE');p=e/'核验'/(name+'_effect.json');z=read(p)
    order=read(e/'work'/(name+'.json'));rows=[]
    for item in z['rows']:
        roles=''.join('A'if k=='original'else'B' for k in item['treatments'])
        units=[];ticks=item['prefix']
        for a in item['records']:
            v=a['metrics'];f=Trace(e/'实验'/v['label']/'slot01')
            units.append(dict(frames=v['inputs'],callbacks=v['callbacks'],cpu=v['cpu_per10k'],peak=v['peak'],p99=v['p99'],
                rate=v['rate'],inclusive=v['cold'],canvas=a['evidence']['canvas_us'],off=v['lanes'][0]['zero_ai'],
                complete_checks=not v['alarms']and not v['page_growth'],receipt=a['receipt'],prefix=ticks,shared=row_times(f,ticks)if ticks>=120 else None))
        row=dict(category=item['room'],tier=item['difficulty'],chapter=order['blocks'][item['index']]['tier'],limit=item['limit'],
               order=roles,runs=units,pairs=[[v['left'],v['right'],v['prefix'],v['changes'],v['missing'],v['state_match']]for v in item['comparisons']])
        verify(measure(row)['same']==item['strict'],'eligibility')
        rows.append(row)
    total=calculate(rows);checked=z['summary']
    for k,k0 in [('rate','rate'),('inclusive','cold'),('cpu','cpu_per10k'),('peak','peak'),('p99','p99'),('canvas','canvas'),('shared','shared')]:
        verify(math.isclose(checked['effects'][k0]['point'],total['effects'][k]),'ratio')
    for k,k0 in [('reference_excess','against_normal'),('pooled_excess','against_both')]:
        verify(math.isclose(checked['distances'][k0]['point'],total[k]),'distance')
    save(out,dict(schema='censored-work/1',review=sha(p),source=z['study'],blocks=rows,expected=total,
        scope='Limited historical engineering inputs. Complete comparisons require four equal workloads. Shorter or nonmatching suffixes stay in the agreement denominator. No architecture or win-rate inference.'))
def audit(path):
    data=json.loads(Path(path).read_bytes());x=data['blocks']
    verify(data['schema']=='censored-work/1'and len({u['receipt']for r in x for u in r['runs']})==4*len(x),'reuse')
    result=calculate(x)
    verify(result==data['expected'],'summary')
    print('checked',len(x),result['all_match'],result['shared'],result['frames'])
    print({k:round(v,6)if v is not None else None for k,v in result['effects'].items()})
    return result
if __name__=='__main__':audit(sys.argv[1])
