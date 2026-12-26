"""After-the-fact reset audit. Setup latency, reset work and active game rate stay separate."""
from __future__ import annotations
from statistics import mean
import math

ARMS=('passive','paced','simulation')

def finite(x):
    return type(x)in (int,float)and math.isfinite(x)

def validate(row):
    mode=row['mode']
    if mode not in ARMS or not all(finite(v) for k,v in row.items() if k!='mode'):
        raise ValueError('unknown mode or nonfinite telemetry')
    frames=row['last']-row['first'];hz=row['frequency']
    if not (frames>0 and hz>0 and row['elapsed']>0 and 0<=row['spent']<=row['elapsed'] and
            0<=row['late']<=row['visits'] and row['nativeSteps']>=0 and row['time1']>=row['time0'] and
            row['fixed1']>=row['fixed0'] and row['skips']==0 and row['visits']in (frames,frames-1)):
        raise ValueError('unaccounted reset interval')
    readers=row['realReads']+row['unscaledReads']+row['dtReads']
    if readers<0 or (readers and mode!='simulation')or (row['spent']and mode!='paced'):
        raise ValueError('crossed assignment')
    real=row['handoffReal']-row['initialReal']
    unscaled=row['handoffUnscaled']-row['initialUnscaled']
    if min(real,unscaled)<-1.e-5:raise ValueError('reversed clock')
    if mode=='simulation'and max(abs(real-frames/60),abs(unscaled-frames/60))>1.e-4:
        raise ValueError('bad handoff')
    return dict(frames=frames,real_s=row['elapsed']/hz,game_elapsed=row['time1']-row['time0'],
                release_elapsed=real,unscaled_elapsed=unscaled,reader_count=readers,native=row['nativeSteps'],
                new_wait_s=row['spent']/hz,observed_hz=frames*hz/row['elapsed'])

def compare_arms(rows):
    if len(rows)!=6 or len({r['sample']for r in rows})!=len(rows):
        raise ValueError('six unique sessions required')
    groups={k:[]for k in ARMS}
    for s in rows:
        v=validate(s['reading'])
        mode=s['reading']['mode']
        if s['mode']!=mode or v['frames']!=s['reset_updates']:
            raise ValueError('inconsistent clock identity')
        groups[mode].append(v)
    if not all(len(t)==2 for t in groups.values()):
        raise ValueError('incomplete allocation')
    levels={a:{k:mean(v[k]for v in g)for k in g[0]}for a,g in groups.items()}
    old=levels['passive'];real=levels['paced'];new=levels['simulation']
    delta0=abs(old['frames']-real['frames']);delta1=abs(new['frames']-real['frames'])
    shrink=(1.-delta1/delta0)if delta0 else None
    ratio=new['real_s']/old['real_s']
    complete=all(x['complete']is True and x['profile']is True and x['guard']is True for x in rows)
    reference=all(0<q['observed_hz']<=62 and q['new_wait_s']>0 for q in groups['paced'])
    engaged=all(v['reader_count']>0 for v in groups['simulation'])
    eligible=bool(complete and reference and engaged and shrink is not None and shrink>=.5 and ratio<=.90)
    return dict(levels=levels,actual_reset_time_ratio=ratio,absolute_gap_prior=delta0,absolute_gap_treatment=delta1,
                gap_reduction=shrink,all_recorded=complete,reference=reference,engaged=engaged,extension_gate=eligible)
