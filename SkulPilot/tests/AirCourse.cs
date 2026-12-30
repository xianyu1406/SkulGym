using System;
using System.Collections.Generic;
using W=SkulGym.MotionWorld;
using B=SkulGym.MotionWorld.Body;
using C=SkulGym.ContactPlanner;
using D=SkulGym.MotionFeedback.Dynamics;
using H=SkulGym.JointHorizon;

namespace SkulGym {
    // Independent decision module. Has no input or output channel to the game.
    // A complete proposal still needs a newly measured observation before use.
    internal static class AirCourse {
        internal const int Direct=0,Leap=1,Full=2;
        internal const int Limit=120,Period=6,Count=150,Continuation=4500;
        internal struct Observation {
            internal W world;
            internal C.Link[][] links;
            internal B body;
            internal D model;
            internal H warnings;
            internal int original,goal,held;
            internal int preserve,incoming;
            internal float originalX,goalX;
            internal bool jump,dash,known;
        }
        internal struct Aim {
            internal int style;
            internal float x;
        }
        internal struct Proposal {
            internal Aim aim;
            internal int jump,dash;
        }
        internal sealed class Flight {
            internal Proposal plan;
            internal int id;
            internal int[] motion;
            internal float[] px,py;
            internal int time,first,roof,wall,exposure,warning;
            internal bool jump,dash,unsafeFloor,spring,belowMargin,dashAtContact;
            internal int support;
            internal float baseCost,bound;
            internal B landed;
            internal bool checkedRoute,complete,limited;
            internal int visits,depth;
            internal float score;
        }
        internal sealed class Report {
            internal int simulations,groundWork,eligible,checks,limited;
            internal bool known;
            internal readonly List<Flight> options=new List<Flight>(Count);
            internal readonly List<Flight> ordered=new List<Flight>();
            internal Flight selected;
        }
        static float Distance(float x,float y,float gx,float gy,D d){
            // Optimistic geometric cue for the screen only; not a reach guarantee.
            float speed=Math.Max(.001f,Math.Max(d.walk,d.air));
            if(d.duration>0)speed=Math.Max(speed,2f*d.reach/(d.duration+1));
            float time=Math.Abs(x-gx)/speed;
            return Math.Max(time,Math.Max(gy-y,0)/Math.Max(d.launch,.001f));
        }
        static void Add(List<Aim> launch,float x){
            if(launch.Count>=10)return;
            foreach(var a in launch)if(a.style==3&&Math.Abs(a.x-x)<1e-4f)return;
            launch.Add(new Aim{style=3,x=x});
        }
        static List<Aim> Guidance(Observation q){
            var options=new List<Aim>(10);
            for(int k=0;k<3;k++)options.Add(new Aim{style=k});
            Add(options,q.originalX);Add(options,q.goalX);
            var a=q.world.decks[q.original];
            Add(options,a.Center(q.body.x,q.body.width+.12f));
            var sorted=new List<KeyValuePair<float,int>>();
            for(int j=0;j<q.world.decks.Length;j++){
                var d=q.world.decks[j];
                if(d.harm||d.pad)continue;
                float stand=d.Center(q.body.x,q.body.width+.12f);
                float cost=Distance(q.body.x,q.body.y,stand,d.y,q.model)+
                   Distance(stand,d.y,q.goalX,q.world.decks[q.goal].y,q.model);
                sorted.Add(new KeyValuePair<float,int>(cost,j));
            }
            sorted.Sort(delegate(KeyValuePair<float,int> x,KeyValuePair<float,int> y){
                int result=x.Key.CompareTo(y.Key);
                return result!=0?result:x.Value.CompareTo(y.Value);
            });
            foreach(var z in sorted){
                if(options.Count>=10)break;
                Add(options,q.world.decks[z.Value].Center(q.goalX,q.body.width+.12f));
            }
            return options;
        }
        internal static int Direction(Aim goal,float x,float band){
            if(goal.style<3)return goal.style;
            return goal.x-x>band?2:goal.x-x< -band?1:0;
        }
        static void Build(List<Proposal> actions,Aim aim,int j,int d){
            if(actions.Count>=Count)throw new InvalidOperationException("plan budget");
            actions.Add(new Proposal{aim=aim,jump=j,dash=d});
        }
        static List<Proposal> Proposals(Observation q,int level){
            if(level<Direct||level>Full)throw new ArgumentOutOfRangeException("level");
            List<Aim> points=Guidance(q);
            var actions=new List<Proposal>(Count);
            foreach(var a in points)Build(actions,a,-1,-1);
            if(level>=Leap&&q.jump)
                for(int t=0;t<=24;t+=Period)foreach(var a in points)Build(actions,a,t,-1);
            if(level==Full&&q.dash&&q.model.observedDash>0){
                for(int t=0;t<=24;t+=Period)foreach(var a in points)Build(actions,a,-1,t);
                if(q.jump)for(int t=0;t<24;t+=Period)
                    foreach(var a in points)Build(actions,a,t,t+Period);
            }
            return actions;
        }
        internal static Flight Simulate(Observation q,Proposal plan,int id,Report report,Flight tape=null){
            var trial=new Flight{plan=plan,id=id,first=-1,support=-1,
                motion=new int[Limit],px=new float[Limit],py=new float[Limit],score=float.PositiveInfinity};
            var b=q.body;
            int held=q.held;
            for(int k=0;k<Limit;k++){
                // In a protected prefix the controller can only maintain its known movement.
                // Deferred actions keep their original clock. Do not slide an early jump.
                if(k<q.preserve&&(k==plan.jump||k==plan.dash))break;
                if(tape!=null&&k+1>=tape.time)break;
                int key=tape!=null?tape.motion[k+1]&3:
                    k<q.preserve?q.incoming:Direction(plan.aim,b.x,q.model.air*.54f);
                if(k==plan.jump){
                    if(!q.jump||b.ceiling||(held&16)!=0||b.airLeft<=0||b.dashLeft>0)break;
                    key|=16;
                }
                if(k==plan.dash){
                    int dir=MotionFeedback.Sign(key);
                    if(!q.dash||!b.canDash||b.dashLeft>0||(held&32)!=0||dir==0||
                       dir!=MotionFeedback.Sign(held)||dir!=b.facing)break;
                    key|=32;
                }
                if(k==0)trial.first=key;
                q.world.Step(ref b,q.model,key);
                report.simulations++;held=key;
                trial.motion[k]=key;trial.px[k]=b.x;trial.py[k]=b.y;
                if(b.launched)trial.jump=true;
                if(b.boosted)trial.dash=true;
                if(b.wall)trial.wall++;
                if(b.ceiling)trial.roof++;
                if(q.world.Exposed(b))trial.exposure++;
                if(q.known&&k<H.Horizon){
                    for(int h=0;h<q.warnings.hazardCount;h++){
                        if(q.warnings.hazards[h].Contains(b,k+1)){trial.warning++;break;}
                    }
                }
                trial.time=k+1;
                if(b.floor>=0){
                    var deck=q.world.decks[b.floor];
                    trial.support=b.floor;trial.landed=b;
                    trial.unsafeFloor=deck.harm;trial.spring=deck.pad;
                    trial.dashAtContact=b.dashLeft!=0;
                    float margin=deck.Margin(b.x);
                    trial.belowMargin=margin<-.01f;
                    trial.baseCost=trial.time+(trial.jump?2:0)+(trial.dash?8:0)+16f*Math.Max(0,b.width+.12f-margin);
                    trial.bound=trial.baseCost+Distance(b.x,b.y,q.goalX,q.world.decks[q.goal].y,q.model);
                    break;
                }
            }
            return trial;
        }
        internal static bool Viable(Flight x,bool known){
            return known&&x.support>=0&&x.first>=0&&!x.spring&&!x.unsafeFloor&&!x.belowMargin&&!x.dashAtContact&&
                x.roof==0&&x.wall==0&&x.exposure==0&&x.warning==0&&x.jump==(x.plan.jump>=0)&&x.dash==(x.plan.dash>=0);
        }
        static int Priority(Flight v,Observation q){
            return v.support==q.goal?0:v.support==q.original?1:2;
        }
        static bool Earlier(Flight a,Flight b){
            return b==null||a.bound<b.bound||a.bound==b.bound&&a.id<b.id;
        }
        internal static bool Score(Observation q,Flight v,Report report){
            report.checks++;
            v.checkedRoute=true;
            if(v.support==q.goal){
                v.score=v.baseCost+Math.Abs(q.goalX-v.landed.x)/q.model.walk;
                v.complete=true;
            }else{
                // A separate solver for each landing: do not inherit evidence from
                // another counterfactual. Only the measured static graph is supplied.
                var planner=new C(q.world,q.links);
                var p=planner.Solve(v.landed,q.goal,q.goalX,q.model,3,Continuation);
                v.limited=planner.Limited;
                v.depth=p.depth;
                v.visits=planner.steps;
                report.groundWork+=planner.steps;
                if(v.limited){report.limited++;return false;}
                if(!p.first.valid||!p.complete)return false;
                v.score=v.baseCost+p.cost;
                v.complete=true;
            }
            if(Single.IsInfinity(v.score)||Single.IsNaN(v.score))
                throw new InvalidOperationException("invalid forecast price");
            return true;
        }
        internal static Report Evaluate(Observation q,int level){
            if(q.preserve<0||q.preserve>Period||q.incoming<0||q.incoming>2)
                throw new ArgumentOutOfRangeException("unknown protected motion");
            if(q.body.floor>=0||q.body.dashLeft>0||q.model.walk<=0||q.model.air<=0||
               q.links.Length!=q.world.decks.Length||q.known&&q.warnings==null)
                throw new ArgumentException("incomplete airborne observation");
            var report=new Report{known=q.known};
            var candidates=Proposals(q,level);
            Flight[] representatives=new Flight[q.world.decks.Length];
            for(int k=0;k<candidates.Count;k++){
                var v=Simulate(q,candidates[k],k,report);
                report.options.Add(v);
                if(!Viable(v,q.known))continue;
                report.eligible++;
                if(Earlier(v,representatives[v.support]))representatives[v.support]=v;
            }
            foreach(var v in representatives)if(v!=null)report.ordered.Add(v);
            report.ordered.Sort(delegate(Flight a,Flight b){
                int priority=Priority(a,q)-Priority(b,q);
                if(priority!=0)return priority;
                return Earlier(a,b)?-1:Earlier(b,a)?1:0;
            });
            foreach(var v in report.ordered){
                if(report.checks>=4)break;
                if(!Score(q,v,report))continue;
                if(report.selected==null||v.score<report.selected.score||
                   v.score==report.selected.score&&v.id<report.selected.id)report.selected=v;
            }
            if(report.groundWork+report.simulations>36000||report.checks>4)
                throw new InvalidOperationException("simulation limit");
            return report;
        }
    }
}
