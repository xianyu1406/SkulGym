// Estimate a handoff before paying for the approach. This is a planner-only
// forecast; the actual impulse, collisions and inputs still come from the game.
using System;
using B=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;

namespace SkulGym {
    internal sealed class LiftProfile {
        struct Event {
            internal float vy,dy;
            internal string actor;
        }
        readonly Event[] observed=new Event[9];
        int offset,count;
        internal int Count {get{return count;}}
        internal void Clear(){offset=count=0;}
        internal void Add(string actor,float vy,float dy) {
            if(String.IsNullOrEmpty(actor)||!(vy>0&&dy>0)||float.IsInfinity(vy)||float.IsInfinity(dy))return;
            observed[offset]=new Event{actor=actor,vy=vy,dy=dy};
            offset=(offset+1)%observed.Length;
            if(count<observed.Length)count++;
        }
        // Use the middle joint measurement, not an independently combined
        // pair of velocity and position. Prefer observations in this form.
        internal bool Read(string actor,out float vy,out float dy,out int within) {
            vy=dy=0;within=0;
            if(count==0)return false;
            for(int i=0;i<count;i++)if(observed[i].actor==actor)within++;
            int k=(within==0?count:within)/2;
            for(int i=0;i<count;i++){
                var r=observed[i];
                if(within>0&&r.actor!=actor)continue;
                int less=0;
                for(int j=0;j<count;j++){
                    if(within>0&&observed[j].actor!=actor)continue;
                    if(observed[j].vy<r.vy||observed[j].vy==r.vy&&j<i)less++;
                }
                if(less==k){vy=r.vy;dy=r.dy;return true;}
            }
            return false;
        }
    }

    internal sealed partial class ContactPlanner {
        internal struct LiftBoundary {
            internal bool active;
            internal Link promise;
            internal B contact;
            internal int ticks;
            internal bool boost;
            internal float future;
        }
        internal struct LiftBid {
            internal bool inspected,exposed,adjust,changed;
            internal int samples,within,steps,shots,left,middle,right;
            internal float speed,shift,leftCost,midCost,rightCost,addition;
            internal LiftBoundary edge;
            internal Link revised;
            internal Continuation leftEnd,midEnd,rightEnd;
            internal Plan original,alternative;
        }
        LiftBoundary boundary;
        internal LiftBoundary Boundary { get {return boundary;} }
        internal bool HasImpulse {
            get{
                for(int j=0;j<scene.decks.Length;j++)if(scene.decks[j].pad)return true;
                return false;
            }
        }
        static float Middle(float a,float b,float c){
            return Math.Max(Math.Min(a,b),Math.Min(Math.Max(a,b),c));
        }

        // All price differences are in control intervals. A failed inner
        // search is uninformative and contributes zero evidence, not infinity.
        float ProbeLanding(LiftBoundary step,int goal,float gx,D d,float shift,
                           float[] extra,ref LiftBid bid,out int destination,out Continuation end) {
            end=default(Continuation);
            destination=-1;
            B pose=step.contact;
            var support=scene.decks[pose.floor];
            pose.x=support.Center(pose.x+shift,0);
            pose.y+=bid.shift;pose.vy=bid.speed;
            int origin=pose.floor;
            pose.floor=-1;pose.ignore=-1;pose.dashLeft=0;
            pose.wall=pose.ceiling=pose.launched=pose.dropped=pose.boosted=false;
            pose.extra=extra;pose.extraAt=0;
            var air=Fork(true);
            Plan predicted=air.Launch(pose,origin,goal,gx,d);
            bid.steps+=air.steps;bid.shots+=air.shots;
            if(!predicted.first.valid||float.IsInfinity(predicted.cost)||float.IsNaN(predicted.cost))return 0;
            destination=predicted.first.edge.target;
            end=new Continuation{floor=destination,x=predicted.first.arrival,
                ticks=step.ticks+1+predicted.first.frames,boost=step.boost||predicted.first.boost>=0};
            if(destination==step.promise.target)return 0;
            return Math.Max(0,predicted.cost-step.future);
        }

        internal LiftBid Preview(B b,int goal,float gx,D d,string actor,LiftProfile model,float[] extra){
            var bid=new LiftBid{left=-1,middle=-1,right=-1};
            if(model==null||model.Count==0||!HasImpulse||b.floor<0||d.walk<=0)return bid;
            bid.samples=model.Count;
            if(!model.Read(actor,out bid.speed,out bid.shift,out bid.within))return bid;
            var prefix=Fork(true);
            bid.inspected=true;
            bid.original=prefix.Solve(b,goal,gx,d);
            bid.alternative=bid.original;
            bid.steps=prefix.steps;bid.shots=prefix.shots;
            bid.edge=prefix.Boundary;
            if(!bid.original.first.valid||!bid.edge.active)return bid;
            bid.exposed=true;
            int next;Continuation contact;
            bid.leftCost=prefix.ProbeLanding(bid.edge,goal,gx,d,-d.walk,extra,ref bid,out next,out contact);bid.left=next;bid.leftEnd=contact;
            bid.midCost=prefix.ProbeLanding(bid.edge,goal,gx,d,0,extra,ref bid,out next,out contact);bid.middle=next;bid.midEnd=contact;
            bid.rightCost=prefix.ProbeLanding(bid.edge,goal,gx,d,d.walk,extra,ref bid,out next,out contact);bid.right=next;bid.rightEnd=contact;
            bid.addition=Middle(bid.leftCost,bid.midCost,bid.rightCost);
            if(!(bid.addition>0)||float.IsInfinity(bid.addition))return bid;
            // Keep preview-only work off the live graph. Holding the full
            // value-type quote is essential: a rounding in the stored Single
            // need not match a newly evaluated intermediate expression.
            var link=bid.edge.promise;
            var input=(Link[][])graph.Clone();
            input[link.source]=(Link[])input[link.source].Clone();
            if(!input[link.source][link.index].Equals(link))
                throw new InvalidOperationException("forecast edge changed");
            bid.revised=Raise(link,bid.addition);
            input[link.source][link.index]=bid.revised;
            var comparison=WithGraph(true,input);
            bid.alternative=comparison.Solve(b,goal,gx,d);
            bid.steps+=comparison.steps;bid.shots+=comparison.shots;
            // Never replace a known usable route by a failed estimate.
            bid.adjust=bid.alternative.first.valid && !float.IsInfinity(bid.alternative.cost)
                       && bid.alternative.cost<=bid.original.cost+bid.addition;
            bid.changed=bid.adjust&&bid.original.first.edge.target!=bid.alternative.first.edge.target;
            return bid;
        }
        internal static Link Raise(Link original,float amount) {
            if(!(amount>0)||float.IsInfinity(amount))throw new ArgumentOutOfRangeException("amount");
            original.price+=amount;
            if(float.IsInfinity(original.price)||float.IsNaN(original.price))
                throw new InvalidOperationException("invalid quote");
            return original;
        }
        internal void ChangeQuote(LiftBid bid,bool apply) {
            Link p=bid.edge.promise;
            if(!bid.exposed||p.op!=4||p.source<0||p.source>=graph.Length||p.index<0||p.index>=graph[p.source].Length)
                throw new InvalidOperationException("out of scope price");
            Link replacement=bid.revised;
            var fingerprint=replacement;fingerprint.price=p.price;
            if(!fingerprint.Equals(p)||!(replacement.price>=p.price)||float.IsInfinity(replacement.price))
                throw new InvalidOperationException("invalid transition");
            var cur=graph[p.source][p.index];
            if(!cur.Equals(apply?p:replacement))
                throw new InvalidOperationException("changed planning input");
            graph[p.source][p.index]=apply?replacement:p;
        }
    }
}
