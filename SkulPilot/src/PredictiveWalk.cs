using System;
using System.Diagnostics;

namespace SkulGym {
    internal sealed partial class Walk {
        internal float WalkingStep(){return motor.Estimate().walk;}
        readonly MotionFeedback motor=new MotionFeedback();
        readonly DepartureFeedback departure=new DepartureFeedback();
        bool launchReturned;
        void CheckDeparture(State s,Floor support){
            // Do not mark a failed route until movement actually started.
            if(!s.grounded||active==null||!active.guided||s.frame!=begin+1||support!=active.a||
                (phaseMask&J)==0||s.ceiling||s.frame!=expectedAt||active.op!=1&&active.op!=2)return;
            if(!departure.Stayed&&!departure.Unconfirmed&&s.held==phaseMask)return;
            launchReturned=true;
            active=null;expectedAt=-1;
            // Keep the calculated takeoff when the body is still in place.
            // Replan immediately if another action carried us elsewhere.
            if(Math.Abs(plan.first.departure-s.footX)>.30f)CancelPlan();
            else plannedAt=s.frame;
        }
        MotionWorld world;
        ContactPlanner planner;
        ContactPlanner.Link[][] worldEdges;
        ContactPlanner.Plan plan;
        MotionWorld.Body expectedFoot;
        int plannedAt=-1000,plannedFrom=-1,plannedTo=-1,expectedAt=-1,nextRepair,lastCommand=-1;
        int phaseMask;
        int graphSolves,graphMisses;
        float destinationX,planHeight,planWidth;
        string planHead;
        int solverDepth,solverWork,solverCalls,solverTick=-1,solverChoice=-1,solverStage;
        long solverTime;
        float lastResidual;
        internal static MotorFrame Motor(State s,int floor){
            return new MotorFrame{tick=s.frame,room=s.room,held=s.held,heading=s.facing,form=s.skull,
                x=s.footX,y=s.footY,vx=s.vx/60f,vy=s.vy/60f,width=s.halfWidth,height=s.bodyHeight,
                ground=s.grounded,wall=s.wallLeft||s.wallRight,ceiling=s.ceiling,surface=floor,
                dashing=s.evasion,ready=s.dashReady,air=s.airJumpCount,
                valid=s.sampled==262143&&s.hasCollider&&s.bodyHeight>.2f&&s.halfWidth>.04f&&
                    !s.blocked&&!s.dialogue&&!s.transformed&&s.hp>0};
        }
        internal void ObserveMotion(State s,int previous){
            graphSolves=graphMisses=0;solverTime=0;solverDepth=solverCalls=solverWork=solverStage=0;solverChoice=-1;solverTick=s.frame;
            lastResidual=-1;
            if(s.frame==0){motor.Reset();CancelPlan();}
            launchReturned=false;
            MotorFrame now=Motor(s,-1);
            motor.Observe(now,previous);
            departure.Observe(now,s.actionType,previous);
            if(s.frame==expectedAt&&s.room==room){
                float dx=s.footX-expectedFoot.x,dy=s.footY-expectedFoot.y;
                lastResidual=(float)Math.Sqrt(dx*dx+dy*dy);
                // Locks, defensive overrides or an unexecuted input invalidate
                // a suffix. Reuse no nominal pose when the actor is elsewhere.
                if(s.held!=phaseMask||previous!=phaseMask||lastResidual>.12f||s.ceiling)
                    nextRepair=s.frame;
            }
        }
        void CancelPlan(){plannedAt=-1000;plannedFrom=plannedTo=-1;expectedAt=-1;plan=new ContactPlanner.Plan();}
        void InvalidateWorld(){
            world=null;planner=null;worldEdges=null;CancelPlan();
        }
        void PrepareWorld(){
            if(world!=null)return;
            var surfaces=new MotionWorld.Deck[floors.Count];
            worldEdges=new ContactPlanner.Link[floors.Count][];
            for(int k=0;k<floors.Count;k++){
                Floor f=floors[k];surfaces[k]=new MotionWorld.Deck(f.l,f.r,f.y,f.thin,f.pad,f.harm);
                worldEdges[k]=new ContactPlanner.Link[edges[k].Count];
            }
            world=new MotionWorld(surfaces,geometry,spikes);
            planner=new ContactPlanner(world,worldEdges);
        }
        // The same static hazards, learned transit costs and recently missed
        // graph edges still matter when testing another landing sequence.
        void RefreshCosts(){
            for(int k=0;k<floors.Count;k++){
                var outgoing=edges[k];
                for(int j=0;j<outgoing.Count;j++){
                    Hop h=outgoing[j];float extra;avoid.TryGetValue(h.Key,out extra);
                    float rise=h.b.y-h.a.y;
                    float ideal=Math.Abs(h.from-h.to)*.13f+(h.op==1?(rise>2.27f?.91f:.59f):.32f)+Math.Max(0,-rise)*.035f;
                    float cost=Math.Max(0,h.seconds-ideal)+extra+h.exposure+LostHere(h)+LearnedTravel(h);
                    if(h.b.harm)cost+=15;
                    worldEdges[k][j]=new ContactPlanner.Link(h.a.id,h.b.id,h.op,h.from,h.to,60*Math.Max(0,cost),j);
                }
            }
        }
        void CountWork(long began){
            solverTime+=Stopwatch.GetTimestamp()-began;
            solverCalls+=planner.shots;solverWork+=planner.steps;
        }
        // Return -1 when the existing controller should decide the move.
        int PredictRoute(State s,Floor cur,Floor dst,float gx){
            if(cur==null||dst==null||cur==dst||cur.harm||cur.pad||dst.pad||edges==null||
                cur.id>=edges.Length||floors.Count>100||s.evasion)return -1;
            var c=Motor(s,cur.id);if(!c.valid)return -1;
            var d=motor.Estimate();
            var b=MotionWorld.From(c);
            bool changed=plannedFrom!=cur.id||plannedTo!=dst.id||Math.Abs(destinationX-gx)>.75f||
                s.skull!=planHead||Math.Abs(s.halfWidth-planWidth)>.05f||Math.Abs(s.bodyHeight-planHeight)>.08f;
            var prev=plan.first;
            // Replan on a new contact or goal. A walk to a chosen takeoff
            // is monitored each tick, with a bounded solve interval.
            int refresh=prev.valid?36:18;
            if(changed||s.frame-plannedAt>=refresh||s.frame<plannedAt){
                long before=Stopwatch.GetTimestamp();
                PrepareWorld();RefreshCosts();
                if(s.skull!=planHead||s.frame-lastCommand>160)planner.Release();
                plan=planner.Solve(b,dst.id,gx,d);
                graphSolves=planner.LastSearches;graphMisses=planner.LastDenied;
                CountWork(before);
                plannedAt=s.frame;plannedFrom=cur.id;plannedTo=dst.id;destinationX=gx;
                planHead=s.skull;planWidth=s.halfWidth;planHeight=s.bodyHeight;
                solverStage=plan.first.valid?1:2;
            }
            if(!plan.first.valid)return -1;
            var move=plan.first;
            var h=move.edge;
            solverDepth=plan.depth;solverChoice=h.target;
            float dx=move.departure-s.footX;
            if(Math.Abs(dx)>Math.Max(.06f,d.walk*.66f)){
                bool trapped=dx>0?s.wallRight:s.wallLeft;
                if(trapped){CancelPlan();return -1;}
                int key=dx<0?L:R;
                note="course "+cur+">"+floors[h.target];
                return key;
            }
            if((h.op==1||h.op==2)&&departure.ShouldHold()){
                note="await actuator";
                return 0;
            }
            active=new Hop{a=cur,b=floors[h.target],from=s.footX,to=move.aim,op=h.op,guided=true,
                control=move};
            begin=s.frame;nextRepair=begin+6;lastCommand=-1;
            plannedAt=-1000;
            return -1;
        }
        int ContinueRoute(State s,Hop step,int age){
            if(age>=128||planner==null||s.skull!=planHead||s.blocked||s.dialogue||s.transformed){
                step.guided=false;return -1;
            }
            var c=Motor(s,s.grounded?step.a.id:-1);
            if(!c.valid){step.guided=false;return -1;}
            var d=motor.Estimate();
            var b=MotionWorld.From(c);
            if(lastCommand>=0&&s.frame-lastCommand>1)nextRepair=s.frame;
            var m=step.control;
            solverDepth=plan.depth;solverChoice=step.b.id;
            if(!s.grounded&&!s.evasion&&s.frame>=nextRepair&&age>0){
                long before=Stopwatch.GetTimestamp();
                bool usable=planner.Repair(b,age,d,ref m);
                CountWork(before);
                solverStage=usable?3:4;
                nextRepair=s.frame+6;
                if(usable){step.control=m;step.to=m.aim;}
                else{
                    step.guided=false;CancelPlan();
                    return -1;
                }
            }
            if(s.grounded&&step.op==1&&age>2){
                // A locked command did not lift the actor. Let the old
                // controller recover rather than assuming an airborne state.
                step.guided=false;CancelPlan();return -1;
            }
            if(s.grounded&&step.op==0&&age>12){step.guided=false;CancelPlan();return -1;}
            int keys=ContactPlanner.Keys(b,m,age,d);
            if((keys&B)!=0&&(!s.dashReady||s.evasion||s.frame-lastDash<=15||
                MotionFeedback.Sign(s.held)!=MotionFeedback.Sign(keys)))keys&=~B;
            if((keys&B)!=0)lastDash=s.frame;
            if((keys&J)!=0){
                if((s.held&J)!=0||s.ceiling||!s.grounded&&s.airJumpCount>0)keys&=~J;
                else {jumpAt=s.frame;if((keys&D)!=0)lastDrop=s.frame;}
            }
            phaseMask=keys;lastCommand=s.frame;
            expectedFoot=b;
            world.Step(ref expectedFoot,d,keys);
            if(!s.evasion&&!expectedFoot.wall&&(keys&(L|R))!=0&&(keys&B)==0)
                expectedFoot.x=s.footX+motor.ForecastX(c,keys);
            expectedAt=s.frame+1;
            note="predict "+step.op+" "+step.a+">"+step.b;
            return keys;
        }
    }
}
