using System;
using System.Diagnostics;

namespace SkulGym {
    internal sealed partial class Walk {
        readonly ImpulseFeedback impulse=new ImpulseFeedback();
        int liftProposals,liftDecision;
        int omitted,changedRoute;
        bool justBound;
        float forecastHeight;
        string previousActor;
        readonly MotionFeedback motor=new MotionFeedback();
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
            var observation=Motor(s,-1);
            motor.Observe(observation,previous);
            var under=s.grounded&&room==s.room?Here(s.footX,s.footY):null;
            impulse.Observe(observation,under!=null&&under.pad,previous);
            liftProposals=liftDecision=omitted=changedRoute=0;forecastHeight=0;justBound=false;
            if(previousActor!=s.skull){
                if(planner!=null)planner.ChangeActor();
                CancelPlan();previousActor=s.skull;
            }
            if(planner!=null&&planner.handoff.Observing){
                bool clean=observation.valid&&room==s.room&&map==s.map&&s.frame==lastCommand+1&&
                    s.held==phaseMask&&previous==phaseMask&&(phaseMask&~(L|R|J|B|D))==0;
                justBound=planner.handoff.Advance(s.frame,clean,under==null?-1:under.id,s.grounded);
                if(justBound)CancelPlan();
            }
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
            JointStudy.Invalidate(this);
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
            omitted+=planner.Excluded;changedRoute+=planner.Rerouted;
            if(planner.Upper!=0)forecastHeight=planner.Upper;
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
                var bid=new ContactPlanner.LiftBid();
                long previewTicks=0;
                var timeGate=new ContactPlanner.TimeGate();
                if(LiftStudy.Active){
                    long previewStart=Stopwatch.GetTimestamp();
                    bid=planner.Preview(b,dst.id,gx,d,s.skull,impulse.profile,impulse.History);
                    timeGate=planner.CompareTimes(b,d,ref bid);
                    previewTicks=Stopwatch.GetTimestamp()-previewStart;
                }
                // No prior bid can change an input before the first different support.
                bool adjust=LiftStudy.Active&&bid.changed&&LiftStudy.Apply;
                if(adjust)planner.ChangeQuote(bid,true);
                try{
                    long copyStart=Stopwatch.GetTimestamp();
                    bool paired=Paths.AllowPair&&planner.handoff.Changes>0;
                    bool survey=GroundSurvey.Active;
                    bool compare=paired||survey;
                    long captureTicks=0;
                    if(compare){
                        long captureStart=Stopwatch.GetTimestamp();
                        if(paired)Paths.checkpoint.Before(s.frame,s.room,version,planner,b,dst.id,gx,d);
                        if(survey)GroundSurvey.Before(s,version,planner,b,dst.id,gx,d);
                        captureTicks=Stopwatch.GetTimestamp()-captureStart;
                    }
                    var check=compare?planner.Fork(true):null;
                    var without=compare?planner.Fork(false):null;
                    long cloneTicks=Stopwatch.GetTimestamp()-copyStart;
                    plan=planner.Solve(b,dst.id,gx,d);
                    graphSolves=planner.LastSearches;graphMisses=planner.LastDenied;
                    CountWork(before);
                    if(compare){
                        solverTime-=cloneTicks;
                        long compareStart=Stopwatch.GetTimestamp();
                        var repeated=check.Solve(b,dst.id,gx,d);
                        var alternative=without.Solve(b,dst.id,gx,d);
                        long elapsed=Stopwatch.GetTimestamp()-compareStart+cloneTicks-captureTicks;
                        if(paired){
                            Paths.checkpoint.After(planner,plan,check,repeated,without,alternative);
                            Paths.Pair(s,b.floor,dst.id,gx,plan,repeated,alternative,elapsed,
                                planner.handoff.Changes,planner.Rerouted);
                        }
                        if(survey)GroundSurvey.After(s,version,lastDash,paired,cloneTicks-captureTicks,
                            elapsed-cloneTicks+captureTicks,planner,plan,check,repeated,without,alternative);
                    }
                }finally{
                    if(adjust)planner.ChangeQuote(bid,false);
                }
                LiftStudy.Record(s,version,b.floor,dst.id,gx,bid,plan,adjust,previewTicks,timeGate);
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
            active=new Hop{a=cur,b=floors[h.target],from=s.footX,to=move.aim,op=h.op,guided=true,
                control=move};
            begin=s.frame;nextRepair=begin+6;lastCommand=-1;
            plannedAt=-1000;
            return -1;
        }
        Hop MeasureLift(State s,Floor liftFloor,Floor dst,float gx,Hop fallback){
            if(s.grounded||s.vy<=0||s.evasion||dst==null||liftFloor==null||!liftFloor.pad||
               edges==null||liftFloor.id>=floors.Count||floors[liftFloor.id]!=liftFloor||
               floors.Count>100||!Motor(s,-1).valid)return fallback;
            long started=Stopwatch.GetTimestamp();
            PrepareWorld();RefreshCosts();
            var body=MotionWorld.From(Motor(s,-1));impulse.Apply(ref body);
            var chosen=planner.Launch(body,liftFloor.id,dst.id,gx,motor.Estimate());
            CountWork(started);
            liftProposals=planner.shots;
            graphSolves=planner.LastSearches;graphMisses=planner.LastDenied;
            solverStage=chosen.first.valid?5:6;
            if(!chosen.first.valid){liftDecision=-1;return fallback;}
            plan=chosen;planHead=s.skull;
            nextRepair=s.frame+6;lastCommand=-1;plannedAt=-1000;
            liftDecision=1;
            var m=chosen.first;
            planner.handoff.Begin(s.frame,liftFloor.id,dst.id,fallback.b.id,m.edge.target);
            return new Hop{a=liftFloor,b=floors[m.edge.target],op=4,from=s.footX,to=m.aim,guided=true,control=m};
        }
        int ContinueRoute(State s,Hop step,int age){
            if(age>=128||planner==null||s.skull!=planHead||s.blocked||s.dialogue||s.transformed){
                step.guided=false;return -1;
            }
            var c=Motor(s,s.grounded?step.a.id:-1);
            if(!c.valid){step.guided=false;return -1;}
            var d=motor.Estimate();
            var b=MotionWorld.From(c);
            if(step.op==4)impulse.Apply(ref b);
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
            int rawKeys=keys,previousDash=lastDash;
            if((keys&B)!=0&&(!s.dashReady||s.evasion||s.frame-lastDash<=15||
                MotionFeedback.Sign(s.held)!=MotionFeedback.Sign(keys)))keys&=~B;
            if((keys&B)!=0)lastDash=s.frame;
            if((keys&J)!=0){
                if((s.held&J)!=0||s.ceiling||!s.grounded&&s.airJumpCount>0)keys&=~J;
                else {jumpAt=s.frame;if((keys&D)!=0)lastDrop=s.frame;}
            }
            if(GroundSurvey.Active)GroundSurvey.Follow(s,version,step.a.id,step.b.id,step.op,age,rawKeys,keys,previousDash);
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
