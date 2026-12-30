using System;
using System.Globalization;
using System.IO;
using UnityEngine;

namespace SkulGym {
    // Diagnostics in the private evidence build. No navigation decisions here.
    internal sealed partial class Walk {
        int requestTick=-1;
        float requestX,requestY;
        bool exact;
        int version;
        void Request(State s,float gx,float gy,bool precise) {
            requestTick=s.frame;requestX=gx;requestY=gy;exact=precise;
        }
        internal static class Paths {
            static StreamWriter motions,rooms,geometry,pairs;
            internal static RouteCheckpoint checkpoint;
            internal static bool AllowPair {get{return active&&pairs!=null;}}
            static TakeoffCoverage coverage;
            static bool active;
            static string F(float x){return x.ToString("R",CultureInfo.InvariantCulture);}
            static string Clean(string s){return (s??"").Replace('\t',' ').Replace('\r',' ').Replace('\n',' ');}
            static StreamWriter Open(string folder,string name){
                return new StreamWriter(new FileStream(Path.Combine(folder,name),FileMode.CreateNew,FileAccess.Write,FileShare.Read),
                    new System.Text.UTF8Encoding(false),131072);
            }
            internal static void Begin(string folder){
                Close();
                if(!NativeSlot.Enabled||!Application.isBatchMode||Environment.GetEnvironmentVariable("PILOT_EVIDENCE_ONLY")!="yes")return;
                if(String.IsNullOrEmpty(folder)||!Path.IsPathRooted(folder)||
                    SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Null)
                    throw new InvalidOperationException("Private observation only");
                LiftStudy.Start(folder);
                ActionStudy.Start(folder);
                ActionOutcome.Start(folder);
                JointStudy.Start(folder);
                Nomination.Start(folder);
                GroundSurvey.Start(folder);
                ReleaseStudy.Start(folder);
                FlightReport.Start(folder);
                motions=Open(folder,"steering.tsv");rooms=Open(folder,"graph.tsv");
                pairs=Open(folder,"route_pair.tsv");
                checkpoint=new RouteCheckpoint(new FileStream(Path.Combine(folder,"solve-inputs.bin"),
                    FileMode.CreateNew,FileAccess.Write,FileShare.Read,65536),RouteCheckpoint.Live);
                pairs.WriteLine("tick\troom\tfrom\tgoal\tgoalX\tx\ty\tmarks\tfiltered\tcopyMatch\tchanged\tfirstChanged\tto\top\tdepth\tlaunch\taim\tdelay\tjump\tdash\taltTo\taltOp\taltDepth\taltLaunch\taltAim\taltDelay\taltJump\taltDash\tmicros");
                geometry=Open(folder,"geometry.tsv");
                geometry.WriteLine("tick\troom\tversion\tshape\ta\tb\tc\td");
                coverage=new TakeoffCoverage();
                motions.WriteLine("tick\troom\tversion\tx\ty\tvx\tvy\twidth\theight\tground\tleft\tright\tceiling\tdash\tevade\tswap\tvisible\tfocused\theld\tmask\trequested\tgoalX\tgoalY\texact\tfrom\tto\tsource\ttarget\tmovement\tlaunch\tland\tage\tattempts\tblocked\tfacing\twhy\thead\tsampled\tair\tjump\tdt\taction\tinputLock\tactorReady\troll\tnominal\tproposals\tselected\ttouchdowns\tdamageTaken\tkills\tstateRoom\tstateMap\tcoins\tshownHp\tplanStage\tdepth\tchoice\tshots\tmodelSteps\tsolveMicroseconds\terror\tproposedMask\tguided\tpredictedTicks\tsecond\tboost\tdelay\tgraphSolves\tmodelDenied\tboundary\tboundaryTarget\tlaunchModel\tlaunchShots\tlearnedImpulse\timpulseAge\tliftColumn\treachMarks\tweakLinks\tfeedbackSkips\theightEstimate\tconfirmedHandoff\tredirectedEdges\talternativeChecks\tfought\tbattleActor\tnextForm");
                rooms.WriteLine("tick\troom\tversion\tkind\tid\ttarget\tleft\tright\ty\tflags\tseconds\tpenalty");
                active=true;
            }
            static string Code(ContactPlanner.Plan p){
                var m=p.first;
                return String.Join("\t",m.valid?m.edge.target:-1,m.valid?m.edge.op:-1,p.depth,
                    F(m.departure),F(m.aim),m.delay,m.second,m.boost);
            }
            internal static void Pair(State state,int src,int dst,float gx,ContactPlanner.Plan live,ContactPlanner.Plan check,
                                      ContactPlanner.Plan off,long duration,int marks,int removed){
                if(!AllowPair)return;
                bool same=live.Equals(check);
                bool changed=live.first.valid!=off.first.valid||(live.first.valid&&live.first.edge.target!=off.first.edge.target);
                pairs.WriteLine(String.Join("\t",state.frame,state.room,src,dst,F(gx),F(state.footX),F(state.footY),marks,
                    removed,same?1:0,live.Equals(off)?0:1,changed?1:0,Code(live),Code(off),
                    F(duration*1000000f/System.Diagnostics.Stopwatch.Frequency)));
            }
            internal static void Close(){
                FlightReport.Close();
                ReleaseStudy.Close();
                GroundSurvey.Close();
                Nomination.End();
                JointStudy.End();
                ActionOutcome.End();
                ActionStudy.End();
                LiftStudy.Close();
                if(checkpoint!=null)checkpoint.Dispose();
                checkpoint=null;
                if(pairs!=null)pairs.Dispose();
                pairs=null;
                if(motions!=null)motions.Dispose();
                if(rooms!=null)rooms.Dispose();
                if(geometry!=null)geometry.Dispose();
                motions=null;rooms=null;geometry=null;active=false;
            }
            static int Id(Floor f){return f==null?-1:f.id;}
            static void Vectors(State s,int version,string kind,float[] v,int stride){
                if(v==null)return;
                for(int i=0;i+stride<=v.Length;i+=stride)
                    geometry.WriteLine(String.Join("\t",s.frame,s.room,version,kind,F(v[i]),F(v[i+1]),F(v[i+2]),stride==4?F(v[i+3]):""));
            }
            internal static void Graph(Walk w,State s){
                if(!active)return;
                w.version++;
                FlightReport.Map(w,s);
                Vectors(s,w.version,"segment",s.segments,4);
                Vectors(s,w.version,"bounds",s.bounds,4);
                Vectors(s,w.version,"spring",s.springs,3);
                Vectors(s,w.version,"spike",s.spikes,4);
                foreach(var a in w.floors) {
                    rooms.WriteLine(String.Join("\t",s.frame,s.room,w.version,"ground",a.id,-1,F(a.l),F(a.r),F(a.y),
                        (a.thin?1:0)|(a.pad?2:0)|(a.harm?4:0),0,0));
                    if(w.edges==null||a.id>=w.edges.Length||w.edges[a.id]==null)continue;
                    foreach(var e in w.edges[a.id]){
                        float penalty;w.avoid.TryGetValue(e.Key,out penalty);
                        rooms.WriteLine(String.Join("\t",s.frame,s.room,w.version,"move",a.id,e.b.id,F(e.from),F(e.to),F(e.b.y),
                            e.op,F(e.seconds),F(penalty)));
                    }
                }
            }
            internal static void Observe(Walk w,State s,int buttons,string reason){
                if(!active)return;
                bool requested=w.requestTick==s.frame;
                bool exposed=ActionStudy.Observe(w,s,buttons);
                bool targeted=Nomination.Offered(s.frame);
                if(!coverage.Include(s.frame,requested||exposed||targeted,buttons))return;
                var x=w.active;var a=w.Here(s.footX,s.footY);var g=requested?w.Target(w.requestX,w.requestY):null;
                motions.WriteLine(String.Join("\t",s.frame,s.room,w.version,F(s.footX),F(s.footY),F(s.vx),F(s.vy),F(s.halfWidth),
                    F(s.bodyHeight),s.grounded?1:0,s.wallLeft?1:0,s.wallRight?1:0,s.ceiling?1:0,s.dashReady?1:0,
                    s.evasion?1:0,s.swapReady?1:0,s.enemyCount,s.interacting,s.held,buttons,requested?1:0,
                    requested?F(w.requestX):"",requested?F(w.requestY):"",requested&&w.exact?1:0,Id(a),Id(g),
                    x==null?-1:x.a.id,x==null?-1:x.b.id,x==null?-1:x.op,x==null?"":F(x.from),x==null?"":F(x.to),
                    x==null?-1:s.frame-w.begin,w.attempts,w.blocked,s.facing,Clean(reason),Clean(s.skull),s.sampled,s.airJumpCount,
                    s.nativeJump?1:0,F(s.unityDt),Clean(s.actionType),s.blocked||s.dialogue?1:0,s.hasCollider?1:0,
                    x!=null&&x.flight.selected?1:0,x!=null&&x.flight.selected?x.flight.land:-1,
                    w.proposals,w.plans,w.touchdowns,F(s.taken),s.kills,w.room,Clean(s.map),s.gold,F(s.hp),
                    w.solverTick==s.frame?w.solverStage:-1,w.solverDepth,w.solverChoice,w.solverCalls,w.solverWork,
                    F(w.solverTime*1000000f/System.Diagnostics.Stopwatch.Frequency),F(w.lastResidual),
                    w.lastCommand==s.frame?w.phaseMask:-1,x!=null&&x.guided?1:0,
                    x!=null&&x.guided?x.control.frames:-1,x!=null&&x.guided?x.control.second:-1,
                    x!=null&&x.guided?x.control.boost:-1,x!=null&&x.guided?x.control.delay:-1,w.graphSolves,w.graphMisses,
                    w.plan.boundary?1:0,x!=null&&x.b.pad?1:0,
                    w.liftDecision,w.liftProposals,w.impulse.Count,w.impulse.Age,
                    x!=null&&x.guided&&x.op==4?F(x.control.lane):"",
                    w.planner==null?0:w.planner.Trained,w.planner==null?0:w.planner.Deferred,w.omitted,F(w.forecastHeight),
                    w.justBound?1:0,w.planner==null?0:w.planner.handoff.Changes,w.changedRoute,
                    ActionStudy.Fought(s.frame)?1:0,ActionStudy.Actor(s.frame),Clean(s.nextSkull)));
                FlightReport.Capture(w,s,buttons,Id(g));
            }
        }
    }
}
