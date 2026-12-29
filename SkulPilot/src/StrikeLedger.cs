using System;
using System.Collections.Generic;

namespace SkulGym {
    // Estimation is local to this launch. Trials have disjoint windows. Only
    // completed observations can change the next pre-decision estimate.
    internal sealed class StrikeLedger {
        internal const int Size=32;
        const int Attack=64;
        sealed class Tail {
            internal int count,hits;
            int cursor;
            readonly int[] items=new int[Size];
            internal void Push(int success){
                hits-=items[cursor];hits+=success;items[cursor]=success;
                cursor=(cursor+1)%Size;count=Math.Min(Size,count+1);
            }
        }
        internal struct Receipt {
            internal string form,reason;
            internal int start,settled,room,actor,issued,first,victim,before,hits;
            internal bool valid,landed,confirmed,ambiguous;
        }
        internal enum State {None,Open,Settled}
        readonly Dictionary<string,Tail> history=new Dictionary<string,Tail>();
        Receipt pending;
        bool running;
        int last;
        internal bool Available {get{return !running;}}
        internal void Reset(){
            history.Clear();running=false;pending=new Receipt();last=-1;
        }
        internal void Recall(string form,out int total,out int landed){
            Tail row;
            if(!String.IsNullOrEmpty(form)&&history.TryGetValue(form,out row)){
                total=row.count;landed=row.hits;
            }else{total=landed=0;}
        }
        internal bool Offer(int tick,int room,string form,int actor,int prior,int issued,bool valid){
            // Basic strike edges only. Mixed skills, held inputs and absent
            // targets do not provide comparable contact opportunities.
            if(running||!valid||String.IsNullOrEmpty(form)||actor==0||tick<0||
               (prior&Attack)!=0||(issued&Attack)==0||(issued&~(Attack|3))!=0)return false;
            pending=new Receipt{start=tick,room=room,form=form,actor=actor,issued=issued,first=-1};
            Recall(form,out pending.before,out pending.hits);
            last=tick;running=true;return true;
        }
        internal void Impact(int tick,int victim,double positive){
            if(!running||tick!=last||victim==0||!(positive>0)||Double.IsInfinity(positive))return;
            if(pending.first<0){pending.first=tick;pending.victim=victim;}
            else if(tick==pending.first&&victim!=pending.victim)pending.ambiguous=true;
        }
        internal State Advance(int tick,int room,string form,int held,bool valid,out Receipt result){
            result=new Receipt();if(!running)return State.None;
            string reason=null;
            if(tick!=last+1)reason="gap";
            else if(room!=pending.room)reason="room";
            else if(form!=pending.form)reason="form";
            else if(!valid)reason="unknown";
            else if(last==pending.start){
                pending.confirmed=held==pending.issued;
                if(!pending.confirmed)reason="input";
            }
            last=tick;
            if(reason==null&&tick-pending.start<JointHorizon.Horizon)return State.Open;
            if(reason==null&&pending.ambiguous)reason="multiple";
            if(reason==null){
                pending.valid=true;pending.landed=pending.victim==pending.actor;
                Tail row;
                if(!history.TryGetValue(form,out row))history.Add(form,row=new Tail());
                row.Push(pending.landed?1:0);reason="complete";
            }
            result=Finish(tick,reason);
            return State.Settled;
        }
        internal Receipt Finish(int tick,string reason){
            if(!running)throw new InvalidOperationException("no strike");
            running=false;pending.settled=tick;pending.reason=reason;return pending;
        }
    }
}
