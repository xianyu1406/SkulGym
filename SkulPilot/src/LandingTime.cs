// Compare estimated arrival times only where two plans can reach the same
// usable position. State, hazard and query data belong to the current episode.
using System;
using Body=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;

namespace SkulGym {
    internal sealed partial class MotionWorld {
        internal bool CanAlign(int floor,float start,float end,float width,float height){
            if(floor<0||floor>=decks.Length||decks[floor].harm||decks[floor].pad||
               !CanWalk(floor,start,end,width,height))return false;
            float lo=Math.Min(start,end)-width,hi=Math.Max(start,end)+width;
            float y=decks[floor].y;
            for(int i=0;i<hazards.Length;i+=4){
                if(hi>hazards[i]&&lo<hazards[i+2]&&y+height>hazards[i+1]&&y<hazards[i+3])
                    return false;
            }
            return true;
        }
    }

    internal sealed partial class ContactPlanner {
        internal struct Continuation {
            internal int floor,ticks;
            internal float x;
            internal bool boost;
        }
        internal struct TimeGate {
            internal bool contrasted;
            internal int rawTarget,directTicks,votes;
            internal int left,middle,right;
            internal bool Permitted {get{return contrasted&&votes>=2;}}
        }
        internal const int UnknownTime=int.MinValue;

        internal static int Duration(Body start,Move move,D d) {
            if(!move.valid||move.frames<=0||d.walk<=0)return 0;
            float band=Math.Max(.06f,d.walk*.66f);
            float gaps=Math.Max(0,Math.Abs(start.x-move.departure)-band);
            return (int)Math.Ceiling(gaps/d.walk)+move.frames;
        }
        internal static int Advantage(MotionWorld world,Body body,D d,Move alternative,int directTicks,Continuation arrival) {
            if(arrival.ticks<=0||directTicks<=0||d.walk<=0||!alternative.valid)return UnknownTime;
            if(alternative.boost>=0&&!arrival.boost)return UnknownTime;
            float from;int spent;
            if(arrival.floor==alternative.edge.target) {
                from=alternative.arrival;spent=directTicks;
            }else if(arrival.floor==body.floor) {
                // The original loop may reposition the actor. Charge for
                // reaching that same position by walking before declining it.
                from=body.x;spent=0;
            }else return UnknownTime;
            if(!world.CanAlign(arrival.floor,from,arrival.x,body.width,body.height))return UnknownTime;
            int alignment=(int)Math.Ceiling(Math.Abs(arrival.x-from)/d.walk);
            return arrival.ticks-spent-alignment;
        }

        internal TimeGate CompareTimes(Body current,D d,ref LiftBid bid) {
            var gate=new TimeGate{rawTarget=-1,left=UnknownTime,middle=UnknownTime,right=UnknownTime};
            if(!bid.changed)return gate;
            var direct=bid.alternative.first;
            gate.contrasted=true;gate.rawTarget=direct.edge.target;
            gate.directTicks=Duration(current,direct,d);
            gate.left=Advantage(scene,current,d,direct,gate.directTicks,bid.leftEnd);
            gate.middle=Advantage(scene,current,d,direct,gate.directTicks,bid.midEnd);
            gate.right=Advantage(scene,current,d,direct,gate.directTicks,bid.rightEnd);
            gate.votes=(gate.left>0?1:0)+(gate.middle>0?1:0)+(gate.right>0?1:0);
            if(!gate.Permitted){bid.adjust=false;bid.changed=false;}
            return gate;
        }
    }
}