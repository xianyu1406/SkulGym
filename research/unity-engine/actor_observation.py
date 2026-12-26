"""Observe prediction exposure, action timing, and events of the unchanged developer player.
The actual damage counter is the target. No assumption that a shield is equivalent to health.
"""
from actor_review import load_actor,spans
from engine_run import *
from horizon_scoring import horizon
import numpy as np

def seal(tag,name):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(tag)+'.json');s=read(p)
    must(not (p.parent/(tag+'-receipts')).exists(),'pre-register before first command')
    save(e/'核验'/(slug(name)+'.json'),dict(issued=stamp(),study=sha(p),
       sources={k:sha(here/k)for k in ['actor_observation.py','actor_review.py','actor_study.py','horizon_scoring.py','test_horizon_scoring.py']},
       target='At an actual forecast invocation, did the observed total taking-damage counter increase during the next 3/9/21 input intervals? End and scene-crossing windows are censored. Hold out frames with no invocation. If more than one row was calculated in a tick, the last current-position output is the only visible score.',
       separation='Separate individual episode results with descriptive in-sample reference only. No confidence intervals based on overlapping windows. Button-stratified associations are not causal. Counts with shield active, actual HP changes, and reads of the total taking-damage counter are distinct. Real player time cannot serve as a same-input speed estimate.'))
    print('PREPARED',tag,name)
def score(folder,t):
    m,frequency,workers,labels=load_actor(folder)
    n=t['actual'];must(len(m['tick'])==n and t['controls']['verified'],'checked actor')
    valid=(m['predictions1']-m['predictions0'])>0
    pressed=m['pressed'].astype('i4')
    issued=m['requested'].astype('i4')
    dash=(pressed&32)!=0;swap=(pressed&512)!=0;defense=dash|swap
    summary=t['controls']['observation']
    must(int(valid.sum())==summary['frames_with_prediction'],'forecast count')
    coordinates=[dict(frame=i,computed=bool(valid[i]),scene=(int(m['room'][i]),int(m['map'][i])),
        counter=float(m['taken'][i]),defense_button=bool(defense[i]))for i in range(n)]
    reports={}
    for key,length in [('harm3',3),('risk9',9),('harm21',21)]:
        for i,row in enumerate(coordinates):row['prediction']=float(m[key][i])
        reports[str(length)]=horizon(coordinates,length)
    del coordinates
    hit=np.flatnonzero(np.diff(m['taken'])>0)+1
    changes=[]
    for i0 in hit:
        i=int(i0);lo=max(0,i-21)
        segment=np.arange(lo,i)
        segment=segment[(m['room'][lo:i]==m['room'][i])&(m['map'][lo:i]==m['map'][i])]
        considered=segment[valid[segment]]
        peak=int(considered[np.argmax(m['risk9'][considered])])if len(considered)else None
        changes.append(dict(tick=i,counter_delta=float(m['taken'][i]-m['taken'][i-1]),
            hp_change=float(m['hp'][i]-m['hp'][i-1]),shield=float(m['shield'][i-1]),read=int(len(considered)),
            prior_dash=(i-segment[dash[segment]]).tolist(),prior_swap=(i-segment[swap[segment]]).tolist(),
            forecast_at_peak=float(m['risk9'][peak])if peak is not None else None,lead=i-peak if peak is not None else None,
            room=int(m['room'][i]),skull=labels[int(m['skull'][i])],intent=labels[int(m['why'][i-1])]))
    observed=(m['scale']>0)&(m['blocked']==0)&(m['dialogue']==0)&(m['interacting']==0)&(m['enemyCount']>0)
    actions=(issued&(64|128|256))!=0
    prior_right=(issued&2)!=0;prior_left=(issued&1)!=0
    transitions=np.flatnonzero(observed[1:]&observed[:-1]&((prior_right[1:]&prior_left[:-1])|(prior_left[1:]&prior_right[:-1])))+1
    active=int(observed.sum())
    return dict(case=t['case'],entry=t['source'],actual=n,ending=t['terminal'],workers=workers,measurements=summary,
      final=t['progress'],forecast=reports,damage_events=changes,hp_drops=int(np.count_nonzero(np.diff(m['hp'])<0)),
      dash_edges=int(dash.sum()),swap_edges=int(swap.sum()),forecasts_at_defense=int(np.count_nonzero(defense&valid)),
      exposed=active,attack_button_exposure=int(np.count_nonzero(actions&observed)),
      consecutive_reversals_in_combat=len(transitions),static_held=t['controls']['unblocked_static_with_input'],
      stationary=t['controls']['unblocked_static'],timing_us=t['controls']['instrumented_us'])
def review(tag,confirmed,seal_name,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(tag)+'.json');plan=read(p)
    stamp0=e/'核验'/(slug(seal_name)+'.json');pre=read(stamp0);source=e/'核验'/(slug(confirmed)+'.json');data=read(source)
    must(sha(p)==data['study']==pre['study']and data['accepted']and len(plan['allocation'])==len(data['rows'])and
         all(sha(here/t)==h for t,h in pre['sources'].items()),'provenance')
    rows=[]
    for q,r in zip(plan['allocation'],data['rows']):
        folder=e/'实验'/q['label']/'slot01'
        must(all(sha(folder/k)==v for k,v in r['measurement'].items()),'actor records')
        a=score(folder,r);rows.append(a);v=a['forecast']['9']
        print(q['label'],r['workers'],r['actual'],r['terminal'],v['overall']['n'],len(a['damage_events']),
              v['overall']['auc'],a['dash_edges'],a['attack_button_exposure'],a['static_held']['longest'],flush=True)
    save(e/'核验'/(slug(out)+'.json'),dict(pre=sha(stamp0),source=sha(source),rows=rows,created=stamp(),target=pre['target'],limits=pre['separation']))
if __name__=='__main__':
    if sys.argv[1]=='freeze':seal(*sys.argv[2:4])
    else:review(*sys.argv[1:5])
