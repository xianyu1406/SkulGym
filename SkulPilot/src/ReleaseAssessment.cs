using System;
using Body=SkulGym.MotionWorld.Body;
using Model=SkulGym.MotionFeedback.Dynamics;

namespace SkulGym {
    // Observation of the original follow command and an independently
    // planned alternative. A clear model trace is not proof of safety.
    internal static class ReleaseAssessment {
        internal struct Path {
            internal int first,leave,land,deck,roof,wall,exposed,warnings;
            internal float x,y;
        }
        internal struct Result {
            internal Path kept,updated;
            internal int key;
            internal string reason;
        }
        internal static Path Predict(MotionWorld world,Body b,Model d,ContactPlanner.Move m,int age,JointHorizon danger){
            var path=new Path{first=-1,leave=-1,land=-1,deck=-1};
            int source=b.floor;
            for(int i=0;i<120;i++){
                int mask=ContactPlanner.Keys(b,m,age+i,d);
                if(i==0)path.first=mask;
                world.Step(ref b,d,mask);
                if(b.ceiling)path.roof++;
                if(b.wall)path.wall++;
                if(world.Exposed(b)||b.floor>=0&&world.decks[b.floor].harm)path.exposed++;
                if(i<JointHorizon.Horizon&&danger!=null){
                    for(int k=0;k<danger.hazardCount;k++){
                        if(!danger.hazards[k].Contains(b,i+1))continue;
                        path.warnings++;break;
                    }
                }
                if(b.floor!=source&&path.leave<0)path.leave=i+1;
                if(path.leave>0&&b.floor>=0){
                    path.land=i+1;path.deck=b.floor;break;
                }
            }
            path.x=b.x;path.y=b.y;return path;
        }
        internal static Result Evaluate(MotionWorld w,Body b,Model d,ContactPlanner.Move old,int age,ContactPlanner.Plan fresh,
                                        JointHorizon danger,int key,int held,bool left,bool right,bool ceiling){
            var a=new Result{key=-1,reason="no_route"};
            a.kept=Predict(w,b,d,old,age,danger);
            var m=fresh.first;
            a.updated=new Path{first=-1,leave=-1,land=-1,deck=-1};
            if(!m.valid)return a;
            a.updated=Predict(w,b,d,m,0,danger);
            float dx=m.departure-b.x;
            bool far=Math.Abs(dx)>Math.Max(.06f,d.walk*.66f);
            a.key=far?(dx>0?2:1):a.updated.first;
            if(!fresh.complete)a.reason="partial";
            else if(m.edge.target!=old.edge.target||m.edge.source!=b.floor)a.reason="different_support";
            else if(m.edge.op!=old.edge.op)a.reason="different_motion";
            else if(far)a.reason="approach";
            else if(left||right||ceiling)a.reason="boundary";
            else if((a.key&16)==0||(a.key&~27)!=0||(held&16)!=0||(key&~11)!=0||
                    ((a.key&8)!=0)!=(m.edge.op==2))a.reason="unavailable";
            else if(a.updated.deck!=m.edge.target||a.updated.land<=0)a.reason="landing";
            else if(a.updated.roof+a.updated.wall+a.updated.exposed>0)a.reason="surface";
            else if(danger==null)a.reason="unknown_risk";
            else if(a.updated.warnings!=0)a.reason="visible_risk";
            else if(a.kept.first!=key)a.reason="superseded";
            else if(a.kept.deck==m.edge.target&&a.kept.land<=a.updated.land)a.reason="no_gain";
            else a.reason="review";
            return a;
        }
    }
}
