"""Both the count of events and the time at risk are needed. No policy learning."""
from defense_clock import *
CLASSES=('not_ready','early_ready','late_ready','fresh_action')
def rate(a,b):return a/b if b else None
def standardize(groups,kind,event):
    cells=[]
    # Indices 0,1 are the contrast. Include zero-injury strata in common support.
    for v in (0,1):
        mask=kind==v
        num=np.bincount(groups[mask&event],minlength=1+int(groups.max(initial=0))).astype('f8')
        den=np.bincount(groups[mask],minlength=len(num)).astype('f8')
        cells.append((num,den))
    (x,a),(y,b)=cells
    overlap=(a>0)&(b>0)
    n=int(overlap.sum());a1=a[overlap];b1=b[overlap]
    weight=a1*b1/(a1+b1)
    left=float(np.average(x[overlap]/a1,weights=weight))*1000 if n else None
    right=float(np.average(y[overlap]/b1,weights=weight))*1000 if n else None
    return dict(n=n,weight=float(weight.sum()),support_a=int(a1.sum()),support_b=int(b1.sum()),
        at_risk_a=int(a.sum()),at_risk_b=int(b.sum()),rate_a=left,rate_b=right,delta=left-right if n else None)

def histories(a):
    new=edges(a);domain=np.cumsum((a&NEW)!=0)
    h=np.arange(12,len(a))
    # Number of preceding non-live observations. Prefix is exclusive of outcome.
    missing=np.r_[0,np.cumsum((a&LIVE)==0)]
    keep=((a[h]&3)!=0)&(domain[h]==domain[h-12])&(missing[h]==missing[h-12])
    h=h[keep]
    def occurred(mask,early=12,late=1):
        p=np.r_[0,np.cumsum(mask!=0)]
        return (p[h-late+1]-p[np.maximum(h-early,0)])>0
    action=occurred(new)
    ready=occurred(a&READY,12,3)
    late=occurred(a&READY,2,1)
    k=np.where(action,3,np.where(ready,1,np.where(late,2,0)))
    danger=occurred(a&HAZARD)
    room=2*domain[h]+((a[h-1]&HOSTILE)>0)
    long=np.maximum(h-60,0)
    enough=(h>=60)&(domain[h]==domain[long])&(missing[h]==missing[long])
    prior=occurred(new,60,13)
    return h,k,room,danger,enough,prior

def compute(bits,amount,back):
    a=np.asarray(bits);h,k,room,hint,full,prior=histories(a)
    event=(a[h]&INJURY)!=0
    before=np.zeros(len(a),dtype='f8')
    before[np.flatnonzero(a&INJURY)]=amount
    attack=(a[h-1]&ATTACK)!=0
    protection=(a[h-1]&COVER)!=0
    rows={}
    for i,name in enumerate(CLASSES):
        mask=k==i;count=int(mask.sum());hits=int(event[mask].sum())
        require(hits==back['backward'][name],'independent reverse count '+name)
        loss=math.fsum(before[h[mask&event]])
        require(abs(loss-back['volume'][name])<1e-6,'loss identity')
        rows[name]=dict(ticks=count,hits=hits,harm=loss,rate=rate(hits*1000,count),attacking=int((mask&attack).sum()),
            protected=int((mask&protection).sum()),hazard=int((mask&hint).sum()),
            attack_hits=int((mask&attack&event).sum()),protected_hits=int((mask&protection&event).sum()))
    require(len(h)==sum(r['ticks']for r in rows.values()) and int(event.sum())+back['backward']['boundary']==back['injuries'],'history coverage')
    levels={z:standardize(scope,k,event)for z,scope in
            [('unadjusted',np.zeros_like(room)),('room',room),('cues',room*2+hint)]}
    subset=(k==0)&full
    recent=dict(history=int(subset.sum()),hits=int((subset&event).sum()),recent=int((subset&prior).sum()),recent_hits=int((subset&prior&event).sum()))
    return dict(class_counts=rows,levels=levels,recent=recent,eligible=len(h),excluded_boundary=back['backward']['boundary'])
