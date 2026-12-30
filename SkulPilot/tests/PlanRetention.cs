using System;
using System.Collections.Generic;
using P=SkulGym.AirCourse;
using B=SkulGym.MotionWorld.Body;
using Clock=System.Diagnostics.Stopwatch;

namespace SkulGym {
    // A consistency experiment in an exact, closed movement model.
    // It must not be attached to an actor: no observation or new warning is fed in here.
    internal static class PlanRetention {
        internal enum Mode { Fixed, Every, Periodic, Carry, PeriodicCarry }
        internal enum End { MissingInitial, NoPlan, Landed, Budget }
        internal struct Iteration {
            internal int index,held,priorDeck,arrival,prospect;
            internal int origin,plannedLanding,plannedLeap,plannedDash,key,landed,consumed,work;
            internal bool solved,used,free,carried;
            internal double before,quote,remaining,after;
            internal float x,y,vy;
            internal long elapsed;
        }
        internal sealed class Run {
            internal Mode scheme;
            internal End stop;
            internal int firstArrival=-1,firstSupport=-1,firstKey=-1,firstJump=-1,firstDash=-1;
            internal double initial=-1;
            internal int finalSupport=-1,steps,updates,work,spent;
            internal readonly List<Iteration> rows=new List<Iteration>();
        }
        static void Check(bool value,string reason){
            if(!value)throw new InvalidOperationException(reason);
        }
        internal static int Cost(int mask){
            return 1+((mask&16)!=0?2:0)+((mask&32)!=0?8:0);
        }
        internal static int Schedule(int offer,int offset){
            return offset<0?-1:offer+offset;
        }
        static bool Carry(Mode m){
            return m==Mode.Carry||m==Mode.PeriodicCarry;
        }
        static bool Due(Mode m,int age){
            return age==0||m==Mode.Every||m==Mode.Carry||
                (m==Mode.Periodic||m==Mode.PeriodicCarry)&&age%P.Period==0;
        }
        static void Legal(P.Observation q,B b,int previous,int key){
            Check(b.floor<0&&key>=0&&(key&~51)==0&&(key&3)!=3,"airborne action");
            if((key&16)!=0)Check(q.jump&&b.airLeft>0&&!b.ceiling&&b.dashLeft==0&&(previous&16)==0,
                               "jump acceptance");
            if((key&32)!=0){
                int side=MotionFeedback.Sign(key);
                Check(q.dash&&b.canDash&&b.dashLeft==0&&q.model.observedDash>0&&
                      (previous&32)==0&&side!=0&&side==MotionFeedback.Sign(previous)&&side==b.facing,
                      "dash acceptance");
            }
        }
        internal static bool Prefer(bool carry,bool hasPlan,double before,double price){
            if(!hasPlan)return price>=0;
            if(price<0)return false;
            return !carry||price<before;
        }
        static Iteration First(int i,B b,int held,P.Flight active,int start,double remaining){
            return new Iteration{index=i,held=held,priorDeck=active==null?-1:active.support,
                arrival=active==null?-1:start+active.time,prospect=-1,origin=-1,plannedLanding=-1,
                plannedLeap=-1,plannedDash=-1,key=-1,landed=-1,before=remaining,quote=-1,remaining=-1,after=-1,
                x=b.x,y=b.y,vy=b.vy};
        }
        internal static Run Simulate(P.Observation start,Mode mode){
            Check(start.known&&start.elapsed==0,"known initial stream");
            var r=new Run{scheme=mode,stop=End.Budget};
            P.Flight active=null;
            int since=-1;
            B pose=start.body;
            int previous=start.held;
            double previousCost=-1;
            bool retain=Carry(mode);
            for(int i=0;i<P.Limit;i++){
                Iteration tick=First(i,pose,previous,active,since,previousCost);
                if(Due(mode,i)&&pose.dashLeft==0){
                    P.Observation q=start;q.body=pose;q.elapsed=i;q.held=previous;
                    // Resource checks at the intended future step are handled by the
                    // original simulator; current depletion cannot be reversed.
                    q.jump=start.jump&&pose.airLeft>0;
                    q.dash=start.dash&&pose.canDash;
                    long begin=Clock.GetTimestamp();
                    var offer=P.Evaluate(q,P.Full);
                    tick.elapsed=Clock.GetTimestamp()-begin;
                    tick.solved=true;tick.work=offer.simulations+offer.groundWork;
                    r.work+=tick.work;r.updates++;
                    P.Flight fresh=offer.selected;
                    if(fresh!=null){
                        tick.quote=fresh.score;tick.prospect=fresh.support;tick.free=true;
                    }
                    if(Prefer(retain,active!=null,previousCost,tick.quote)){
                        active=fresh;since=i;previousCost=tick.quote;tick.used=true;
                    }else if(active!=null&&retain){
                        tick.carried=true;
                    }else{
                        Check(active==null||!retain,"missing certificate");
                        r.stop=active==null?End.MissingInitial:End.NoPlan;
                        r.rows.Add(tick);break;
                    }
                }
                Check(active!=null,"no offered plan");
                int at=i-since;
                Check(0<=at&&at<active.time,"retained step age");
                int key=active.motion[at];
                Legal(start,pose,previous,key);
                if(i==0){
                    r.firstArrival=active.time;r.firstSupport=active.support;
                    r.initial=previousCost;r.firstKey=key;r.firstJump=active.plan.jump;r.firstDash=active.plan.dash;
                }
                if(retain&&i>0)Check(previousCost<=tick.before,"value did not decrease");
                tick.origin=since;
                tick.plannedLanding=since+active.time;
                tick.plannedLeap=Schedule(since,active.plan.jump);
                tick.plannedDash=Schedule(since,active.plan.dash);
                tick.remaining=previousCost;tick.key=key;
                start.world.Step(ref pose,start.model,key);
                Check(pose.x==active.px[at]&&pose.y==active.py[at],"suffix prediction changed");
                Check(pose.launched==((key&16)!=0)&&pose.boosted==((key&32)!=0),"physical ability");
                Check(!pose.ceiling&&!pose.wall&&!start.world.Exposed(pose),"static intersection");
                if(i<JointHorizon.Horizon){
                    for(int k=0;k<start.warnings.hazardCount;k++)
                        Check(!start.warnings.hazards[k].Contains(pose,i+1),"absolute warning");
                }
                tick.consumed=Cost(key);r.spent+=tick.consumed;
                previousCost-=tick.consumed;
                tick.after=previousCost;tick.landed=pose.floor;
                Check(previousCost>=0,"nonnegative remaining price");
                if(retain)Check(previousCost+r.spent<=r.initial,"initial progress bound");
                r.rows.Add(tick);r.steps++;
                previous=key;
                if(pose.floor>=0){
                    Check(pose.floor==active.support&&i+1==since+active.time,"first contact");
                    r.stop=End.Landed;r.finalSupport=pose.floor;
                    break;
                }
            }
            return r;
        }
    }
}
