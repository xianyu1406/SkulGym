"""Recompute the four clock interventions from aggregate counters only.
This is an engineering experiment, never a task-success test.
"""
import statistics,math,json
from pathlib import Path

def require(ok,why):
    if not ok:raise ValueError(why)

def export(root,key):
    path=root/'核验'/key/'clock.json'
    controls=root/'核验'/(key+'_uses.json')
    def load(p):return json.loads(p.read_bytes())
    a=load(path);b=load(controls)
    require(a['study']==b['protocols'][key]and set(a['episodes'])==set(b['runs']),'protocol split')
    sessions=[]
    for name,rows in a['episodes'].items():
        clean=[]
        for x,y in zip(rows,b['runs'][name],strict=True):
            require(x['frames']==y['frames']and x['third']==y['first_room3']and x['seq']==y['seq'],'milestone')
            clocks={k:x['epochs'][k] for k in ['managedGap','policyGap','unscaledGap']}if y['seq']else {}
            clean.append(dict(observed={k:x[k] for k in ['seq','frames','terminal','second','third','third_wall','first_enemy','wall','pause_inputs']},
                gaps=clocks,gate={k:y[k]for k in ['time_checked','predicted_errors','first_pass','before_pass_rejects','first_press','held']},
                flags={k:y['flags'].get(k,0)for k in '0123'}))
        sessions.append(dict(case=rows[0]['case'],arm=rows[0]['setting'],observations=clean))
    return dict(sessions=sessions,source=a['study'],analysis=a['audit'],use_audit=b['source'],
        scope='One process per arm and starting scene. A first interval followed by two hot resets. No assumed RNG match or independent within-process trials.',
        outcome=measure(sessions))

def measure(sessions):
    arms=['none','managed','policy','both']
    expected={(c,m)for c in ['castle','mirror']for m in arms}
    require({(s['case'],s['arm'])for s in sessions}==expected and len(sessions)==8,'incomplete factorial')
    summary={}
    for s in sessions:
        c,m=s['case'],s['arm'];runs=s['observations']
        require(len(runs)==3,'warm reset pair')
        for j,r in enumerate(runs):
            v=r['observed'];counters=r['flags'];gate=r['gate']
            require(v['seq']==j and v['frames']==sum(counters.values()),'input count')
            require(gate['time_checked']==counters['2']+counters['3'],'gate opportunity')
            for k in ['second','third','first_enemy']:
                require(v[k]is None or 0<=v[k]<v['frames'],'observed index')
            if j:
                for part in ['managed','policy']:
                    gap=r['gaps'][part+'Gap'];enabled=m in ('both',part)
                    require(math.isfinite(gap)and (not enabled or gap>=0.),'rollback in continuous domain')
            else:require(r['gaps']=={},'first entry')
        cold=runs[0]['observed']['third'];hot=[r['observed']['third']for r in runs[1:]]
        summary[c+'/'+m]=dict(cold=cold,hot=hot,reached=sum(v is not None for v in hot),
           shift=statistics.mean(hot)-cold if None not in hot and cold is not None else None,
           rejections=sum(r['flags']['2']for r in runs[1:]),
           initial_rejections=sum(r['gate']['before_pass_rejects']for r in runs[1:]),
           inputs=sum(r['observed']['frames']for r in runs),
           regressions=sum(r['gate']['predicted_errors']for r in runs))
    return summary

def verify(artifact):
    data=json.loads(artifact.read_bytes())
    stats=measure(data['sessions']);require(stats==data['outcome'],'aggregate mismatch')
    print('PASS reset interval experiment',len(stats),'processes',sum(q['inputs']for q in stats.values()),'actions')

if __name__=='__main__':verify(Path(__file__).parent/'data/reset-intervals.json')
