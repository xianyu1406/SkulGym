"""Compare throughput definitions retrospectively. Bounds use actual batch completion times.
Holding a key does not mean a hit landed, and combat exposure is not a reward.
"""
from engine_run import *
from live_budget import marks
from decision_pass import expose,strict_int
from collections import Counter,defaultdict
import gzip,numpy as np,statistics

def quantile(values):
    return dict(n=len(values),median=statistics.median(values)if values else None)
def milestones(rows):
    report={}
    for k in rows[0]['marks']:
        seen=[r['marks'][k]for r in rows if r['marks'][k]is not None]
        report[k]=dict(reached=len(seen),attempts=len(rows),
           median_s_lower=statistics.median(x['lower']for x in seen)if seen else None,
           median_s_upper=statistics.median(x['upper']for x in seen)if seen else None,
           median_index=statistics.median(x['index']for x in seen)if seen else None)
    return report
def totals(rows):
    seconds=sum(r['wall']for r in rows);n=sum(r['frames']for r in rows)
    interaction={k:sum(x['live'][k]['n']for x in rows)for k in rows[0]['live']}
    return dict(wall=seconds,n=n,rates=dict(any=n/seconds,**{k:q/seconds for k,q in interaction.items()}),
       shares={k:v/n for k,v in interaction.items()},ends=Counter(x['terminal']for x in rows),marks=milestones(rows))
def run(observed,label):
    e=envroot('SKUL_EVIDENCE');p=e/'核验'/(slug(observed)+'.json');v=read(p)
    must(v['alignment']['misaligned']==v['alignment']['held_issues']==0,'independent alignment')
    series=defaultdict(list)
    for r in v['alignment_cases']:
        loc=e/'实验'/slug(r['tag']);opt=read(loc/'manifest.json')['options']
        if opt['repeats']!=3:continue
        h=loc/'slot01';seq=r['episode'];journal=h/('sample-%03d'%seq);folder=h/('e%03d'%seq)
        keys=read(journal/'planmeta.json')['columns'].split()
        log=journal/'ledger.bin.gz'
        must(sha(log)==r['ledger']and sha(folder/'latest.json')==r['end'],'ledger drift')
        with gzip.open(log,'rb')as f:mat=np.frombuffer(f.read(),dtype='<f4').reshape(-1,len(keys))
        live=strict_int(mat[:,keys.index('live')]);room=strict_int(mat[:,keys.index('room')])
        observed0=expose(live)
        must(len(live)==r['frames']and all(np.sum(arr)==r['live'][k]['n']for k,arr in observed0.items()),'active steps')
        batches=read(folder/'batches.json')
        must(batches[-1][0]==len(live)and abs(batches[-1][2]-r['wall'])<.1,'wall endpoints')
        config=opt['extra']
        scheme='clock_wall'if config['LAB_CLOCK']=='wall'else'initial_virtual'if config.get('LAB_CONTINUITY')!='both'else'continuous'if config.get('LAB_UNSCALED_CARRY')=='1'else'partial'
        row=dict(r,marks=marks(live,room,batches),case=opt['case'],scheme=scheme,batchlog=sha(folder/'batches.json'))
        series[opt['case']+'/'+scheme].append(row)
    expected={scene+'/'+k for scene in ['castle','mirror']for k in ['clock_wall','initial_virtual','continuous','partial']}
    must(set(series)==expected and all(len(q)==3 for q in series.values()),'include all sessions')
    summary={k:totals(seq)for k,seq in series.items()};comparison={}
    for c in ['castle','mirror']:
        a=summary[c+'/clock_wall'];b=summary[c+'/continuous']
        comparison[c]={k:b['rates'][k]/a['rates'][k]if a['rates'][k]else None for k in ['any','ready','encounter','fighting']}
    save(e/'核验'/(slug(label)+'.json'),dict(groups=series,summary=summary,comparison=comparison,base=sha(p),code=sha(Path(__file__)),
        limits='Post-hoc comparison of different clock builds, outcome lengths, occupancy and logged states. One process with three dependent segments per cell. Rates exclude startup and resets. No independent per-seed or win-rate inference.'))
    for k,x in summary.items():
        m=x['marks']['fight_3000']
        print(k,x['n'],round(x['rates']['any'],2),round(x['rates']['fighting'],2),m['reached'],
              round(m['median_s_lower']or 0,2),round(m['median_s_upper']or 0,2))
    print('RATIO',comparison)
if __name__=='__main__':run(*sys.argv[1:3])
