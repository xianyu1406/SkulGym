"""Unit checks on source counts and elapsed clocks. No audio stream is accessed."""
import math,sys,json
from pathlib import Path
def verify(v,why):
    if not v:raise ValueError(why)
def profile(samples):
    verify(samples and samples[0]['tick']==0,'missing origin')
    clips=unknown=visible=active=playing=loaded=fail=other=0;prev=None;measured=[];elapsed=0.;valid=True
    for r in samples:
        verify(all(type(x)is int and x>=0 for k,x in r.items()if k!='clock')and
            math.isfinite(r['clock'])and r['clock']>=0 and r['frequency']>0 and
            r['missing']+r['unloaded']+r['loading']+r['loaded']+r['failed']+r['other']==r['clips']and
            r['unknown']<=r['clips']-r['missing']and (r['reported']>0)==(r['unknown']+r['missing']<r['clips'])and
            r['playing']<=r['active']<=r['sources'],'partition')
        if prev is not None:
            a=prev
            verify(r['tick']>a['tick']and r['wall']>a['wall']and a['frequency']==r['frequency'],'order')
            step=(r['tick']-a['tick'])/60;host=(r['wall']-a['wall'])/r['frequency'];dsp=r['clock']-a['clock']
            measured.append(dict(start=a['tick'],stop=r['tick'],wall=host,nominal=step,dsp=dsp,
               wall_ratio=dsp/host,nominal_ratio=dsp/step,changed_room=r['room']!=a['room']))
            valid=valid and dsp>=0
        elapsed+=r['scan']/r['frequency']
        clips=max(clips,r['clips']);unknown=max(unknown,r['unknown']);visible=max(visible,r['reported'])
        playing=max(playing,r['playing']);active=max(active,r['active']);loaded=max(loaded,r['loaded'])
        fail+=r['failed'];other+=r['other'];prev=r
    totals={k:sum(v[k]for v in measured)for k in ('wall','nominal','dsp')}
    rates={k:totals['dsp']/totals[k]if measured and valid else None for k in ('wall','nominal')}
    return dict(snapshots=len(samples),peak_clips=clips,peak_unknown=unknown,peak_reported=visible,
       peak_active=active,peak_playing=playing,peak_loaded=loaded,failure_observations=fail,other=other,
       scan_seconds=elapsed,monotone=valid,intervals=measured,elapsed=totals,ratios=rates)
if __name__=='__main__':
    for arg in sys.argv[1:]:
        for m in json.loads(Path(arg).read_bytes())['samples']:
            x=m['inventory'];verify(profile(x['raw'])==x['summary'],'result')
            print(m['case'],x['summary']['ratios'])
