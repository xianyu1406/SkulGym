using System;

namespace SkulGym {
    // Input acknowledgement and physical completion are different observations.
    // This state machine never chooses a key or controls a character. The caller
    // may request a fresh trajectory once, at a still valid decision point.
    internal sealed class MovementReceipt {
        internal enum End {
            None, Applied, Discontinuous, BadReadback, LeftOrigin,
            NoOwner, ChangedGoal, OtherAction, Expired, Reconsider, EndOfTrace
        }
        internal const int Lifetime=24;
        internal struct Observation {
            internal int tick,room,graph,actor,generation,floor,goal,source,target,operation,focus;
            internal string form;
            internal int executed,held,issued,age;
            internal bool readable,grounded,requested,guided,changedPlan,canStart;
            internal bool quiet,press,priorReleased,wasSubmitted;
            internal bool OwnsRoute {
                get {return requested&&guided&&goal>=0&&source>=0&&target>=0&&target!=source;}
            }
            internal bool Begin {
                get {return readable&&grounded&&OwnsRoute&&floor==source&&age==0&&
                            press&&priorReleased&&wasSubmitted;}
            }
        }
        internal struct Result {
            internal int prior;
            internal End reason;
            internal bool began;
        }
        bool pending;
        Observation start;
        int lastInput,last;
        internal bool Pending {get{return pending;}}
        internal int Origin {get{return pending?start.tick:-1;}}

        internal void Clear(){
            pending=false;last=-1;lastInput=0;start=new Observation();
        }
        internal MovementReceipt(){Clear();}

        End Review(Observation now){
            if(!now.readable||now.tick!=last+1||now.room!=start.room||now.graph!=start.graph||
               now.actor!=start.actor||now.form!=start.form||now.generation!=start.generation||
               now.executed<start.executed)return End.Discontinuous;
            if(now.held!=lastInput)return End.BadReadback;
            if(now.executed!=start.executed)return End.Applied;
            if(!now.grounded||now.floor!=start.floor)return End.LeftOrigin;
            if(now.tick-start.tick>Lifetime)return End.Expired;
            if(now.press||!now.quiet)return End.OtherAction;
            if(!now.OwnsRoute)return End.NoOwner;
            if(now.changedPlan||now.goal!=start.goal||now.source!=start.source||
               now.target!=start.target||now.operation!=start.operation||now.age!=now.tick-start.tick||
               (now.focus!=0&&start.focus!=0&&now.focus!=start.focus))return End.ChangedGoal;
            if(now.priorReleased&&now.canStart)return End.Reconsider;
            return End.None;
        }
        internal Result Observe(Observation now){
            var result=new Result{prior=Origin};
            if(pending){
                result.reason=Review(now);
                if(result.reason!=End.None)pending=false;
            }
            if(!pending&&now.Begin){
                start=now;pending=true;result.began=true;
            }
            last=now.tick;lastInput=now.issued;
            return result;
        }
    }
}
