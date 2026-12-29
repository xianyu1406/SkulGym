using System;
using System.IO;
using System.Text;
using Clock=System.Diagnostics.Stopwatch;

namespace SkulGym {
    // Full local inputs are separated from the observation of the subsequent
    // action. One copy of the geometry per change, no game assets or names.
    internal sealed class JointTape:IDisposable {
        readonly BinaryWriter w;
        int n,worlds,last=-1;
        bool closed;
        internal JointTape(Stream output){
            w=new BinaryWriter(output);
            w.Write(Encoding.ASCII.GetBytes("SGJOIN01"));w.Write(JointHorizon.Horizon);w.Write(Clock.Frequency);
        }
        void Vector(float[] values){
            w.Write(values==null?0:values.Length);
            if(values!=null)for(int i=0;i<values.Length;i++)w.Write(values[i]);
        }
        internal void Scene(int room,int version,MotionWorld model,float[] segments,float[] hazards){
            w.Write((byte)1);w.Write(room);w.Write(version);worlds++;
            w.Write(model.decks.Length);
            foreach(var d in model.decks){
                w.Write(d.l);w.Write(d.r);w.Write(d.y);w.Write(d.thin);w.Write(d.pad);w.Write(d.harm);
            }
            Vector(segments);Vector(hazards);
        }
        static void Outcome(BinaryWriter b,JointHorizon.Outcome o){
            b.Write(o.path);b.Write(o.actor);b.Write(o.first);b.Write(o.window);b.Write(o.floor);b.Write(o.clipped);
            b.Write(o.risk);b.Write(o.loss);b.Write(o.remaining);b.Write(o.progress);
            b.Write(o.finishX);b.Write(o.finishY);b.Write(o.score);b.Write(o.attackOnly);
            b.Write(o.lethal);b.Write(o.unpriced);
        }
        internal static void Result(BinaryWriter b,JointHorizon.Result r){
            b.Write(r.valid);b.Write(r.unanimous);
            b.Write(r.selected);b.Write(r.baseIndex);b.Write(r.calls);b.Write(r.nominal);b.Write(r.slow);b.Write(r.fast);
            Outcome(b,r.best);Outcome(b,r.stay);Outcome(b,r.attack);Outcome(b,r.defense);
        }
        internal void Decision(int tick,int room,int version,string form,int previous,int chosen,JointHorizon.Context s,
            JointHorizon model,JointHorizon.Result result,long solve){
            if(worlds==0||tick<=last||s.body.extra!=null)throw new InvalidOperationException("input chronology");
            w.Write((byte)2);w.Write(tick);w.Write(room);w.Write(version);w.Write(form);w.Write(previous);w.Write(chosen);
            var b=s.body;
            w.Write(b.x);w.Write(b.y);w.Write(b.vy);w.Write(b.width);w.Write(b.height);
            w.Write(b.facing);w.Write(b.floor);w.Write(b.airLeft);w.Write(b.dashLeft);w.Write(b.dashSide);
            w.Write(b.canDash);w.Write(b.wall);w.Write(b.ceiling);w.Write(b.launched);w.Write(b.dropped);w.Write(b.boosted);
            w.Write(b.ignore);w.Write(b.extraAt);
            var d=s.dynamics;
            w.Write(d.walk);w.Write(d.air);w.Write(d.launch);w.Write(d.g);w.Write(d.drop);w.Write(d.reach);
            w.Write(d.duration);w.Write(d.observedDash);w.Write(d.strides);w.Write(d.leaps);
            w.Write(s.health);w.Write(s.shield);w.Write(s.reach);
            w.Write(s.protectedSteps);w.Write(s.dashSafety);w.Write(s.attackDelay);w.Write(s.trials);w.Write(s.landed);w.Write(s.canJump);
            w.Write(model.targetCount);w.Write(model.hazardCount);w.Write(model.overflow);
            for(int i=0;i<model.targetCount;i++){
                var c=model.targets[i];w.Write(c.id);w.Write(c.slot);w.Write(c.deck);
                w.Write(c.x);w.Write(c.y);w.Write(c.vx);w.Write(c.vy);
                w.Write(c.half);w.Write(c.height);w.Write(c.gapX);w.Write(c.gapY);w.Write(c.prior);w.Write(c.hidden);
            }
            for(int i=0;i<model.hazardCount;i++){
                var h=model.hazards[i];
                w.Write(h.x);w.Write(h.y);w.Write(h.vx);w.Write(h.vy);
                w.Write(h.w);w.Write(h.h);w.Write(h.amount);w.Write(h.ux);w.Write(h.uy);w.Write(h.rx);w.Write(h.ry);
                w.Write(h.start);w.Write(h.end);
            }
            w.Write(solve);Result(w,result);
            n++;last=tick;
        }
        public void Dispose(){
            if(closed)return;
            w.Write((byte)0);w.Write(worlds);w.Write(n);w.Write(last);
            w.Dispose();closed=true;
        }
    }
}
