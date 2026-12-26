"""Two-factor button interventions on a frozen recorded path. Never run as a player policy."""
from __future__ import annotations
import math

DASH=32
LEVELS=('original','release','extra','move')
def require(ok,text):
    if not ok:raise ValueError(text)
def valid(k):
    return type(k)is int and 0<=k<1<<18 and k&3!=3 and k&12!=12

def assignment(actions,counter,lead=6,horizon=180):
    """Pre-action counter increase at h reflects the interval controlled by h-1."""
    require(len(actions)==len(counter)>0 and all(valid(x)for x in actions),'controls')
    require(all(math.isfinite(x)for x in counter)and type(lead)is int and lead>0 and
            type(horizon)is int and horizon>=60,'range')
    event=next((i for i in range(1,len(counter))if counter[i]>counter[i-1]),None)
    if event is None:return dict(eligible=False,why='no counter increase')
    earlier=next((j for j in range(event-1,-1,-1)if actions[j]&DASH),None)
    later=event-1-lead;end=event+horizon
    if earlier is None or earlier<=0 or later<=earlier+1 or end>len(actions):
        return dict(eligible=False,why='no distinct pre-event pair or observation window',event=event)
    if (actions[earlier-1]|actions[earlier+1]|actions[later-1]|actions[later]|actions[later+1])&DASH:
        return dict(eligible=False,why='a press is held or adjacent',event=event)
    return dict(eligible=True,event=event,earlier=earlier,later=later,end=end,duration=end-earlier)
def modify(actions,design,arm):
    require(arm in LEVELS and design['eligible'],'unknown intervention')
    a=design['earlier'];b=design['later'];n=design['end']
    require(0<a<b<n<=len(actions)and actions[a]&DASH and not actions[b]&DASH,'extent')
    expected=[]
    values=list(actions[:n])
    if arm in ('release','move'):values[a]&=~DASH;expected.append(a)
    if arm in ('extra','move'):values[b]|=DASH;expected.append(b)
    require([i for i in range(n)if values[i]!=actions[i]]==expected and
            all(values[i]^actions[i]==DASH for i in expected)and all(valid(x)for x in values),'intervention boundary')
    return values
def contrasts(rows):
    require(set(rows)==set(LEVELS),'complete factorial')
    a,b,c,d=(rows[k]for k in LEVELS)
    require(all(type(x)in (int,float)and math.isfinite(x)for x in (a,b,c,d)),'endpoint')
    return dict(omit=b-a,insert=c-a,move=d-a,insert_after_omit=d-b,interaction=(d-b)-(c-a))
