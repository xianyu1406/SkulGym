"""Persistent exploration across a ceiling. Keep the best escape direction
until the lip is actually reached, an ascent appears or the objective changes."""
from terrain import axis,sign,side,Link

class Gallery:
    def __init__(self):
        self.probe=None
        self.refused={}
        self.touch=-300
        self.armed=-300
        self.scorebook=[]
        self.recent=[]
    def discard(self,t,fail):
        if self.probe and fail:
            self.refused[self.probe["tag"]]=t+560
        self.probe=None

    def start(self,s,t,o,a):
        g=a.g;p=g.current
        x,y=s["footX"],s["footY"]
        if not p or p.kind!=1 or p.span()<4.1 or o["dy"]<5.27:return
        if t-a.f.last_damage<114 and (t-(a.started or 0))<162:return
        # Pick a path already giving access to the upper layer before
        # attempting lateral exploration. Unreachable edges are excluded.
        if any(e.mode in ("rise","pad","bounce") and e.dst.y>y+.4 and e.risk<2
               and g.ban.get(e.key(),0)<=t and g.edge_errors[e.key()]<2 for e in g.traces):return
        head=s["rays"][4]+s["bodyHeight"]*.5
        if head>o["dy"]+.8:return
        runs=[]
        for k in (1,-1):
            tag=(round(y*2),k)
            if self.refused.get(tag,-1)>t:continue
            reach=min((p.edge(k)-x)*k-.36,s["rays"][side(k)]-.56)
            if reach<1.32:continue
            # A few sparse side rays can underestimate the true ceiling
            # length. Probe the boundary of what has actually been seen.
            pos=x+k*reach
            risk=max(g.price(x+reach*k*u,y,t) for u in (.2,.5,.78,1))
            if risk>3.5:continue
            marks=[a.survey.coverage.get((round((x+reach*k*u)/1.2),round(y*1.5)),-9999) for u in (.5,.8,.97)]
            fresh=sum(t-h>365 for h in marks)
            aperture=g.headroom(pos,y)>head+1.22
            value=reach*.34+fresh*1.9+aperture*1.2-risk+.38*(k*o["dx"]>0)
            runs.append((value,k,tag,reach))
        if not runs:return
        score,k,tag,dist=max(runs)
        if score<1.2:return
        self.scorebook=runs
        self.probe=dict(tag=tag,way=k,at=t,base=y,far=x,last=t,head=head,kind="ceiling")

    def guide(self,s,t,d,o,a):
        if not o or d.get("task") not in ("explore","exit","reward") or s["enemyCount"] or s["blocked"] or o.get("popup"):
            self.discard(t,False);return
        if not s["grounded"]:return
        g=a.g;p=g.current
        if not p:return
        x,y=s["footX"],s["footY"]
        if not self.probe:self.start(s,t,o,a)
        q=self.probe
        if not q:return
        k=q["way"]
        if abs(y-q["base"])>.52 or o["dy"]<3.74:
            self.discard(t,False);return
        if (x-q["far"])*k>.32:q.update(far=x,last=t)
        if t-q["at"]>362 or t-q["last"]>63:
            self.discard(t,True);return
        air=s["rays"][4]+s["bodyHeight"]*.5
        run=s["rays"][side(k)]
        if (air>q["head"]+1.42 and air>5.4 or any(e.mode in ("rise","pad") and e.dst.y>y+.6 and (e.depart-x)*k>-.88 and
            e.risk<2 and g.ban.get(e.key(),0)<=t for e in g.traces)):
            self.discard(t,True)
            if air>5.4 and s["rays"][4]>4.8 and not s["motionClip"] and t-a.motion.last_launch>18:
                a.motion.reset_flight();a.motion.flight.call=None;a.motion.last_launch=t
                return 3+axis(k),"open_column"
            return
        if run<.68 or not p.inside(x+k*.25):
            self.discard(t,True);return
        if g.price(x+.57*k,y,t)>2.7:
            self.discard(t,True);return
        d["lateral"]=q.copy()
        return axis(k),"probe_clearance"
