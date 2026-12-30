using System;
using System.IO;
using Clock=System.Diagnostics.Stopwatch;
using Query=SkulGym.AirCourse.Observation;
using Recheck=SkulGym.SuffixReview;

// This controller can only append reports. It has no reference to the game or any input port.
namespace SkulGym {
    internal sealed class ObservedFlight {
        internal const int Horizon=24,MaxWindows=64,MaxSamples=256;
        internal enum Signal { Outside, NotReady, Eligible, Open, Continue, Break, Budget, Absent }
        internal struct Boundary {
            internal int tick,room,version,actor,issued,held,source,target,goal,stage;
            internal bool eligible,present,fought;
            internal string form;
            internal bool Same(Boundary old){
                return tick==old.tick+1&&room==old.room&&version==old.version&&
                   form==old.form&&held==old.issued&&actor==old.actor&&source==old.source&&
                   target==old.target&&goal==old.goal;
            }
            internal bool Trigger {get{return stage==3||stage==4;}}
        }
        internal sealed class Scope {
            internal int frames,samples,windows,age;
            internal bool verified;
            Boundary last;
            internal Signal Advance(Boundary x){
                if(x.tick!=frames||x.issued<0||x.issued>262143)
                    throw new InvalidDataException("observation sequence");
                frames++;
                bool previous=age>0;
                int elapsed=age;
                age=0;verified=false;
                if(!x.present)return Signal.Absent;
                if(!x.eligible)return x.Trigger?Signal.NotReady:Signal.Outside;
                if(x.issued>2||x.source<0||x.target<0||x.goal<0||String.IsNullOrEmpty(x.form))
                    throw new InvalidDataException("illegal scope");
                if(previous&&(elapsed>=Horizon||!x.Same(last)))return Signal.Break;
                if(!previous&&!x.Trigger)return Signal.Eligible;
                if(samples>=MaxSamples||(!previous&&windows>=MaxWindows))return Signal.Budget;
                if(!previous)windows++;
                age=elapsed+1;
                verified=previous&&x.actor!=0&&x.fought&&last.fought;
                samples++;
                last=x;
                return previous?Signal.Continue:Signal.Open;
            }
        }
        // Every counterfactual ceases to observe immediately after a deviating action.
        static readonly Recheck.Mode[] Modes={Recheck.Mode.Free,Recheck.Mode.Protected,
                                             Recheck.Mode.Feedback,Recheck.Mode.Reuse};
        readonly AirCourse.Flight[] active=new AirCourse.Flight[Modes.Length];
        Query before;
        int preceding=-2;
        static void Proposal(BinaryWriter b,AirCourse.Flight x){
            b.Write(x!=null);
            if(x==null)return;
            b.Write(x.time);b.Write(x.support);b.Write(x.first);
            b.Write(x.plan.jump);b.Write(x.plan.dash);b.Write(x.plan.aim.style);
            b.Write(x.plan.aim.x);b.Write(x.score);b.Write(x.landed.x);
            for(int k=0;k<x.time;k++){
                b.Write(x.motion[k]);b.Write(x.px[k]);b.Write(x.py[k]);
            }
        }
        static AirCourse.Report Ask(BinaryWriter b,Query q,int keep){
            q.preserve=keep;
            long begin=Clock.GetTimestamp();
            var report=AirCourse.Evaluate(q,AirCourse.Full);
            long spent=Clock.GetTimestamp()-begin;
            b.Write(report.simulations);b.Write(report.groundWork);b.Write(report.checks);
            b.Write(report.limited);b.Write(spent);
            Proposal(b,report.selected);
            return report;
        }
        internal void Measure(BinaryWriter w,Boundary x,Query q,bool continued,bool tracked){
            if(x.tick<=preceding||continued!=(x.tick==preceding+1)||tracked&&!continued||
               x.issued!=q.incoming||x.held!=q.held||x.target!=q.original||x.goal!=q.goal)
                throw new InvalidDataException("window mismatch");
            w.Write(x.source);w.Write(x.target);w.Write(x.goal);w.Write(x.actor);
            w.Write(q.originalX);w.Write(q.goalX);w.Write(q.held);w.Write(tracked);
            w.Write(q.jump);w.Write(q.dash);w.Write(q.known);
            w.Write(q.known?q.warnings.hazardCount:0);
            var d=q.model;
            w.Write(d.walk);w.Write(d.air);w.Write(d.launch);w.Write(d.g);w.Write(d.drop);w.Write(d.reach);
            w.Write(d.duration);w.Write(d.observedDash);w.Write(d.strides);w.Write(d.leaps);
            var plain=Ask(w,q,0);
            bool need=plain.selected!=null&&plain.selected.first!=q.incoming;
            w.Write(need);
            var guard=need?Ask(w,q,1):plain;
            for(int i=0;i<Modes.Length;i++){
                bool on=!continued||active[i]!=null;
                w.Write(on);
                if(!on)continue;
                var use=Recheck.Select(Modes[i],q,before,continued?active[i]:null,true,plain,guard,tracked);
                w.Write(use.looked);w.Write(use.protectedSolve);w.Write(use.tookSuffix);
                w.Write(use.proposal);w.Write(use.attempted);w.Write(use.ticks);
                if(use.attempted){
                    var r=use.review;
                    w.Write((int)r.reasons);w.Write(r.air);w.Write(r.ground);
                    Proposal(w,r.eligible);
                }
                Proposal(w,use.plan);
                active[i]=use.plan!=null&&use.plan.first==x.issued?use.plan:null;
            }
            // The warning collector belongs to this observation only.
            q.warnings=null;before=q;preceding=x.tick;
        }
    }
}
