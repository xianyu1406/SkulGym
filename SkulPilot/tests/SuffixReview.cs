using System;
using P=SkulGym.AirCourse;
using Timer=System.Diagnostics.Stopwatch;

namespace SkulGym {
    // Current measurements are authoritative. Never use this state after an
    // unobserved input. No future sample is needed to invalidate a plan.
    internal static class SuffixReview {
        internal enum Mode { Free, Protected, Tape, Feedback, Reuse }
        [Flags] internal enum Reason {
            None=0,Readback=1,Target=2,Context=4,Unknown=8,PastContact=16,MissingJump=32,
            MissingDash=64,Early=128,Late=256,Support=512,Roof=1024,Wall=2048,Ground=4096,
            Threat=8192,Contact=16384,Ability=32768,NoRoute=65536,Limit=131072,NoLanding=262144
        }
        internal sealed class Review {
            internal P.Flight proposed,eligible;
            internal Reason reasons;
            internal int air,ground;
        }
        internal sealed class Selected {
            internal bool attempted,looked,protectedSolve,tookSuffix;
            internal Review review;
            internal P.Flight plan;
            internal int proposal=-1;
            internal long ticks;
        }
        static int Remaining(int t){
            return t<=0?-1:t-1;
        }
        internal static Review Test(P.Observation q,P.Observation prior,P.Flight old,bool tape,bool same,bool tracked=false){
            var r=new Review();
            if(old==null||old.time<1||old.motion[0]!=old.first||q.preserve!=0)
                throw new ArgumentException("missing command tape");
            if(!same||prior.world!=q.world)r.reasons|=Reason.Context;
            if((q.held&63)!=old.first)r.reasons|=Reason.Readback;
            if(q.original!=prior.original||q.originalX!=prior.originalX||
               q.goal!=prior.goal||(!tracked&&q.goalX!=prior.goalX))r.reasons|=Reason.Target;
            if(!q.known||q.warnings==null)r.reasons|=Reason.Unknown;
            if(old.time<=1)r.reasons|=Reason.PastContact;
            var request=old.plan;
            request.jump=Remaining(old.plan.jump);
            request.dash=Remaining(old.plan.dash);
            if(request.jump>=0&&(!q.jump||q.body.airLeft<=0))r.reasons|=Reason.MissingJump;
            if(request.dash>=0&&(!q.dash||q.model.observedDash<=0||!q.body.canDash))r.reasons|=Reason.MissingDash;
            if(r.reasons!=Reason.None)return r;
            var report=new P.Report();
            P.Flight v=P.Simulate(q,request,-1,report,tape?old:null);
            r.proposed=v;r.air=report.simulations;
            if(tape){
                for(int t=0;t<v.time;t++)
                    if(v.motion[t]!=old.motion[t+1])throw new InvalidOperationException("tape identity");
                if(v.support>=0&&v.time<old.time-1)r.reasons|=Reason.Early;
                if(v.support<0&&v.time==old.time-1)r.reasons|=Reason.Late;
            }
            if(v.support<0){
                r.reasons|=v.time<(tape?old.time-1:P.Limit)?Reason.Ability:Reason.NoLanding;
            }else if(v.support!=old.support)r.reasons|=Reason.Support;
            if(v.roof>0)r.reasons|=Reason.Roof;
            if(v.wall>0)r.reasons|=Reason.Wall;
            if(v.exposure>0||v.unsafeFloor)r.reasons|=Reason.Ground;
            if(v.warning>0)r.reasons|=Reason.Threat;
            if(v.spring||v.belowMargin||v.dashAtContact)r.reasons|=Reason.Contact;
            if(v.jump!=(request.jump>=0)||v.dash!=(request.dash>=0))r.reasons|=Reason.Ability;
            if(r.reasons!=Reason.None)return r;
            if(!P.Viable(v,q.known))throw new InvalidOperationException("unclassified refusal");
            bool ok=P.Score(q,v,report);
            r.ground=report.groundWork;
            if(r.air>P.Limit||r.ground>P.Continuation)throw new InvalidOperationException("verification cost");
            if(!ok)r.reasons|=v.limited?Reason.Limit:Reason.NoRoute;
            else r.eligible=v;
            return r;
        }
        internal static Selected Select(Mode mode,P.Observation q,P.Observation before,
                    P.Flight old,bool same,P.Report free,P.Report protect,bool tracked=false){
            var choice=new Selected();
            P.Flight usable=null;
            if(old!=null&&mode>=Mode.Tape){
                var start=Timer.GetTimestamp();
                // Only the caller can establish object identity at this control.
                // Terrain, readback, movement and the fresh continuation price are still required.
                choice.review=Test(q,before,old,mode==Mode.Tape,same,tracked);
                choice.attempted=true;
                choice.ticks=Timer.GetTimestamp()-start;
                usable=choice.review.eligible;
            }
            P.Flight proposal=null;
            if(mode!=Mode.Reuse||usable==null){
                choice.looked=true;
                proposal=free.selected;
                if(mode!=Mode.Free&&proposal!=null&&proposal.first!=q.incoming){
                    choice.protectedSolve=true;
                    if(protect.selected!=null){
                        if(protect.selected.first!=q.incoming)throw new InvalidOperationException("premature switch");
                        choice.proposal=1;
                        proposal=protect.selected;
                    }
                }
                if(choice.proposal<0&&proposal!=null)choice.proposal=0;
            }
            if(usable!=null&&(proposal==null||usable.score<=proposal.score)){
                choice.tookSuffix=true;
                choice.plan=usable;
            }else choice.plan=proposal;
            return choice;
        }
    }
}
