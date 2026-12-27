using System;
using System.Collections.Generic;

namespace SkulGym {
    // A route edge can be physically possible but consistently redirected
    // by the actuator. Keep that evidence separate from geometric reach.
    internal sealed partial class HandoffFeedback {
        struct Promise : IEquatable<Promise> {
            public int origin,claimed,goal;
            public bool Equals(Promise other){
                return origin==other.origin&&claimed==other.claimed&&goal==other.goal;
            }
            public override int GetHashCode(){
                unchecked{return (origin*397^claimed)*397^goal;}
            }
        }
        readonly HashSet<Promise> revised=new HashSet<Promise>();
        Promise pending;
        int next,chosen;
        internal bool Observing {get;private set;}
        internal int Changes {get{return revised.Count;}}
        internal int Accepted {get;private set;}
        internal void CopyAppliedInto(HandoffFeedback other){
            other.Clear();
            foreach(var entry in revised)other.revised.Add(entry);
            other.Accepted=Accepted;
        }
        internal void Clear(){revised.Clear();Observing=false;Accepted=0;}
        internal void Goal(int support){
            if(Observing&&support!=pending.goal)Observing=false;
        }
        internal void Begin(int tick,int origin,int goal,int before,int after){
            Observing=false;
            if(tick<0||origin<0||goal<0||before<0||after<0||before==origin||after==origin)return;
            pending=new Promise{origin=origin,claimed=before,goal=goal};
            chosen=after;next=tick+1;Observing=true;
        }
        internal bool Advance(int tick,bool actual,int support,bool onGround){
            if(!Observing)return false;
            if(tick!=next||!actual){Observing=false;return false;}
            next++;
            if(!onGround)return false;
            Observing=false;
            if(support<0)return false;
            // Positive evidence can reopen a previously redirected edge.
            if(support==pending.claimed)return revised.Remove(pending);
            if(support!=chosen)return false;
            Accepted++;return revised.Add(pending);
        }
        internal bool Redirected(int origin,int claimed,int goal){
            return revised.Contains(new Promise{origin=origin,claimed=claimed,goal=goal});
        }
    }
}
