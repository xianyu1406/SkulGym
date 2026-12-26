"""Audit an engine's legacy any-key reader against the virtual action bindings.

No game, plug-in, or controller is loaded here. Inputs are observation rows.
Missing next-frame confirmations remain unknown. UI reads may happen more than
once in a single frame, so retain both call counts and distinct frame counts.
"""
from pathlib import Path
from collections import Counter
import csv,hashlib,json,math,sys

def verify(v,reason):
    if not v:raise ValueError(reason)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def legal(k,all_keys):
    return type(k)is int and 0<=k<=all_keys and k&3!=3 and k&12!=12
def device_rows(controls,devices,mode,bits=18):
    """Join on native frame ID, not UI loop index or wall time."""
    verify(mode in ('audit','mapped')and 4<=bits<=30,'configuration')
    all_keys=(1<<bits)-1
    lookup={};prior=-1
    for index,item in enumerate(controls):
        f=int(item['unity']);k=int(item['key'])
        verify(f>prior and int(item['tick'])==index and legal(k,all_keys),'timeline')
        lookup[f]=(index,k);prior=f
    prev=-1
    for i,item in enumerate(devices):
        verify(item['mode']==mode and int(item['row'])==i,'order')
        f,real,k,h,p,s,b,y=(int(item[a])for a in ('unity','physical','request','held','pressed','sampled','binding','effective'))
        verify(f>=prev and f>=0 and real in (0,1)and y in (0,1)and legal(k,all_keys)and
              0<=s<=all_keys and 0<=p<=all_keys and 0<=h<=all_keys,'input')
        prev=f;pair=lookup.get(f)
        good=bool(s==all_keys and h==k and h!=0 and b==f)
        joined=pair is not None and pair[1]==k
        verify(not good or joined,'request missing at confirmed control')
        verify(bool(y)==bool(real or (mode=='mapped'and good)),'adapter truth table')
        yield dict(frame=f,tick=pair[0]if joined else None,request=k,joined=joined,
           held=h,physical=bool(real),effective=bool(y),confirmed=good,pressed=bool(p&h),current=f==b,full=s==all_keys)
def summarize(rows,mode):
    it=list(rows);last=-1;c=Counter();frames=set();eligible=set();first=None
    for r in it:
        f=r['frame'];verify(f>=last and mode in ('audit','mapped'),'order')
        last=f;frames.add(f);c['calls']+=1
        valid=r['full']and r['current']and r['request']>0 and r['request']==r['held']
        verify(valid==r['confirmed']and(not valid or r['joined']and r['tick']is not None),'evidence')
        verify(r['effective']==bool(r['physical']or valid and mode=='mapped'),'output')
        if r['request']==0:c['neutral']+=1
        if not r['joined']:c['unpaired']+=1
        if r['physical']:c['physical']+=1
        if r['effective']:c['effective']+=1
        if valid:
            c['observed']+=1;eligible.add(f)
            if not r['physical']:
                if first is None:first=dict(frame=f,tick=r['tick'],mask=r['held'],edge=r['pressed'])
                c['device_only']+=1
                if r['effective']:c['joined_response']+=1
    return {k:c[k]for k in ('calls','neutral','unpaired','physical','effective','observed','device_only','joined_response')}|dict(
            distinct_frames=len(frames),distinct_observed=len(eligible),first=first)
def stage(r):
    if int(r['home']):return 'home'
    if int(r['ui'])&6:return 'result_panel'
    if int(r['ui'])&1:return 'credits'
    if not int(r['map']):return 'between_scenes'
    if int(r['out'])>0 and int(r['map'])!=int(r['previous']):
        return 'playable_after' if int(r['owns'])else 'controlled_after'
    return 'before_track'
def split(controls,bits=18):
    c=Counter();parts=[];prev=None;all_keys=(1<<bits)-1
    for i,r in enumerate(controls):
        k=int(r['key']);f=int(r['unity'])
        verify(i==int(r['tick'])and legal(k,all_keys)and f>=0,'control')
        if prev is not None:
            verify(f>prev[0],'engine frames')
            if int(r['binding'])==prev[0]and int(r['sample'])==all_keys:
                c['matched'if int(r['held'])==prev[1]else'mismatch']+=1
            else:c['unknown']+=1
        prev=(f,k)
        if not parts or parts[-1]['stage']!=stage(r):
            parts.append(dict(stage=stage(r),start=i,end=i,first=f,last=f,keys=Counter(),travel=0.,dt=0.,x=None))
        a=parts[-1];x=float(r['x']);dt=float(r['dt'])
        verify(math.isfinite(x)and math.isfinite(dt)and dt>=0,'visible state')
        if a['x']is not None:a['travel']+=abs(x-a['x'])
        a['x']=x;a['end']=i+1;a['last']=f;a['keys'][str(k)]+=1;a['dt']+=dt
    for a in parts:
        a.pop('x');a['dt']=round(a['dt'],6);a['travel']=round(a['travel'],6);a['keys']=dict(a['keys'])
    return dict(count=sum(x['end']-x['start']for x in parts),parts=parts,
        **{k:c[k]for k in ('matched','mismatch','unknown')},last_observation_missing=bool(parts))
def tab(p):
    with p.open('rt',encoding='utf-8-sig',newline='')as f:yield from csv.DictReader(f,delimiter='\t')
def check_segments(data):
    n=0;prior=-1
    for part in data['parts']:
        verify(part['start']==n and part['end']>n and sum(part['keys'].values())==part['end']-n,'coverage')
        verify(part['last']>=part['first']>prior and part['last']-part['first']>=part['end']-n-1 and
            all(legal(int(k),262143)and type(v)is int and v>0 for k,v in part['keys'].items()),'keys')
        prior=part['last'];n=part['end']
    verify(n==data['count']and data['last_observation_missing']==bool(n)and
        all(type(data[k])is int and data[k]>=0 for k in ('matched','mismatch','unknown'))and
        data['matched']+data['mismatch']+data['unknown']==max(0,n-1),'accounting')
def extract(root,mode):
    ui=root/'return.tsv';dev=root/'device.tsv';events=root/'story.tsv'
    s=split(tab(ui));check_segments(s)
    mask=None
    if mode is not None:
        mask=summarize(device_rows(tab(ui),tab(dev)if dev.exists()else (),mode),mode)
    counts=Counter();timepoints=[];markers=[]
    if events.is_file():
        for item in tab(events):
            name=item['kind'];typ=item['group'];t=int(item['tick'])
            if typ=='time'and name=='game':timepoints.append([t,float(item['value'])])
            if typ in ('advance','finish')and 'WaitForTriggered+'in name:
                n=int(item['value']);counts[typ]+=n
                markers.append([t,typ,n])
    files={p.name:sha(p)for p in (ui,dev,events)if p.is_file()}
    return dict(sources=files,device=mask,mode=mode,ui=s,wait=dict(advance=counts['advance'],finish=counts['finish'],
        periods=markers),game_deltas=timepoints)
def assess(record):
    """Separate the technical handoff from the user's mission and new main clears."""
    check_segments(record['ui']);w=record['wait'];v=record['device']
    for k in ('advance','finish'):
        verify(w[k]==sum(t[2]for t in w['periods']if t[1]==k),'wait counts')
    if v is not None:
        verify(0<=v['device_only']<=v['observed']<=v['calls'] and
            v['joined_response']==(v['device_only']if record['mode']=='mapped'else 0)and
            v['effective']==v['physical']+v['joined_response'] and
            0<=v['distinct_observed']<=v['distinct_frames']<=v['calls'],'key count')
    earned=record['game']
    verify(all(type(earned[k])is bool for k in ('terminal','alive','king_event','committed','exported',
        'reopened','same_file','king_retained'))and type(earned['wins_before'])is int and earned['wins_before']>=0,'progress')
    if earned['committed']:
        verify(type(earned['wins_after'])is int and earned['wins_after']>=0 and
               type(earned['continued'])is bool and type(earned['goal_met'])is bool,'cold facts')
        verify(earned['exported']and earned['reopened']and earned['same_file'],'missing re-import')
    cleared=bool(earned['terminal']and earned['alive']and earned['king_event']and earned['committed']and
        earned['reopened']and earned['king_retained']and not earned['continued']and
        earned['wins_after']>=earned['wins_before'])
    ok=bool(v and v['joined_response']and not v['physical']and not v['unpaired']and not record['ui']['mismatch'])
    return dict(king_handoff=cleared,isolated_input_supported=ok,unverified_ui=record['ui']['unknown']+int(record['ui']['last_observation_missing']),
        count_change=earned['wins_after']-earned['wins_before']if earned['committed']else None,
        goal_met=earned['goal_met']if earned['committed']else None)
if __name__=='__main__':
    for arg in sys.argv[1:]:
        doc=json.loads(Path(arg).read_bytes())
        for r in doc['rows']:
            verify(assess(r)==r['classification'],'classification')
            print(r['label'],r['classification'])
