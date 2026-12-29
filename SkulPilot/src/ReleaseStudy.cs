using System;
using System.IO;
using System.Globalization;
using Timer=System.Diagnostics.Stopwatch;

namespace SkulGym {
    internal sealed partial class Walk {
        // Observe or submit one verified movement. Copy the planner before
        // every optional solve. Nothing here mutates the original graph.
        internal static partial class ReleaseStudy {
            static readonly MovementReceipt receipts=new MovementReceipt();
            static readonly JointHorizon geometry=new JointHorizon();
            static readonly EscapePlan sensor=new EscapePlan();
            static RouteCheckpoint queries;
            static StreamWriter flow,proposals,hits;
            static int tick,begun,closed,offers,count,measured;
            static long overhead;
            internal static bool Active {get{return queries!=null;}}
            static string Number(double v){return v.ToString("R",CultureInfo.InvariantCulture);}
            static StreamWriter Tab(string dir,string name,string fields){
                var w=new StreamWriter(new FileStream(Path.Combine(dir,name),FileMode.CreateNew,FileAccess.Write,
                    FileShare.Read,65536),new System.Text.UTF8Encoding(false),65536);
                w.WriteLine(fields);return w;
            }
            internal static void Start(string dir){
                string mode=Environment.GetEnvironmentVariable("GYM_RELEASE_CAPTURE");
                if(String.IsNullOrEmpty(mode))return;
                if((mode!="observe"&&mode!="single")||Active||!GroundSurvey.Active||!JointStudy.Active||!ThreatTrace.Active||
                   !JumpWitness.Active||!ActionOutcome.Enabled||!NativeSlot.Enabled||!UnityEngine.Application.isBatchMode||
                   UnityEngine.SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Null||
                   Environment.GetEnvironmentVariable("PILOT_EVIDENCE_ONLY")!="yes"||
                   Environment.GetEnvironmentVariable("GYM_NOMINATION")!="control"||
                   Environment.GetEnvironmentVariable("GYM_LIFT_PREVIEW")!="observe")
                    throw new InvalidOperationException("private release observation only");
                BeginChecks(dir,mode);
                receipts.Clear();sensor.Reset();geometry.Clear();tick=begun=closed=offers=count=measured=0;overhead=0;
                flow=Tab(dir,"attempts.tsv","kind\ttick\torigin\tstatus\tbutton\theld\ttotal\twork");
                hits=Tab(dir,"contact-health.tsv","seq\ttick\tvictim\traw\tcredit\tcurrent\tmaximum");
                string path="first\tleave\tland\tdeck\troof\twall\texposed\twarnings\tx\ty";
                proposals=Tab(dir,"release-observations.tsv",
                    "origin\ttick\troom\tversion\tsource\ttarget\tgoal\top\tage\tcurrent\theld\tgoalX\tknown\tboxes\tvalid\tcomplete\tdepth\tselected\tkind\tplanned\tapproach\twhy\twork\tmicros\told_"+
                    path.Replace("\t","\told_")+"\tnew_"+path.Replace("\t","\tnew_"));
                queries=new RouteCheckpoint(new FileStream(Path.Combine(dir,"release-inputs.bin"),FileMode.CreateNew,
                    FileAccess.Write,FileShare.Read,65536),RouteCheckpoint.Live);
            }
            internal static void Credit(int at,int id,double raw,double net,double now,double maximum){
                if(!Active)return;
                hits.WriteLine(String.Join("\t",++count,at,id,Number(raw),Number(net),Number(now),Number(maximum)));
            }
            static string Format(ReleaseAssessment.Path p){
                return String.Join("\t",p.first,p.leave,p.land,p.deck,p.roof,p.wall,p.exposed,p.warnings,Number(p.x),Number(p.y));
            }
            static int Id(Floor f){return f==null?-1:f.id;}
            static MovementReceipt.Observation Read(Walk w,State s,int key){
                var ev=s.jumpEvidence;
                var move=w.active;
                bool standing=s.grounded&&s.room==w.room&&s.map==w.map;
                Floor floor=standing?w.Here(s.footX,s.footY):null;
                bool asked=w.requestTick==s.frame;
                var goal=asked?w.Target(w.requestX,w.requestY):null;
                bool valid=(ev.flags&(JumpWitness.Read|JumpWitness.Valid|JumpWitness.Changed))==
                            (JumpWitness.Read|JumpWitness.Valid)&&Motor(s,-1).valid;
                int op=move==null?-1:move.op;
                int prior=w.lastCommand==s.frame?w.phaseMask:-1;
                bool movable=(ev.flags&(JumpWitness.Blocked|JumpWitness.Bound))==0;
                return new MovementReceipt.Observation{
                    tick=s.frame,room=s.room,graph=w.version,actor=s.playerId,generation=ev.epoch,form=s.skull,
                    floor=Id(floor),goal=Id(goal),source=move==null?-1:Id(move.a),target=move==null?-1:Id(move.b),
                    operation=op,focus=ActionStudy.Actor(s.frame),
                    executed=ev.groundJumps+ev.airJumps+ev.drops+ev.other,held=s.held,issued=key,
                    age=move==null?-1:s.frame-w.begin,readable=valid,grounded=(ev.flags&JumpWitness.Ground)!=0,
                    requested=asked,guided=move!=null&&move.guided,changedPlan=w.solverTick==s.frame&&(w.solverStage==1||w.solverStage==2),
                    canStart=movable&&!s.evasion&&ev.active>0&&(op!=2||floor!=null&&floor.thin),
                    quiet=(key&~11)==0,press=(key&16)!=0&&(s.held&16)==0,priorReleased=(s.held&16)==0,
                    wasSubmitted=prior==key&&(key&~27)==0};
            }
            static int Offer(Walk w,State s,MovementReceipt.Observation q,int origin,long started,bool terminal){
                offers++;
                var old=w.active;
                if(w.world==null||w.planner==null||old==null||!old.guided||!old.control.valid||
                   old.a.id!=q.floor||old.b.id!=q.target||!q.canStart||!q.OwnsRoute)
                    throw new InvalidDataException("no movement to reconsider");
                var body=MotionWorld.From(Motor(s,q.floor));var d=w.motor.Estimate();
                var plan=w.planner.Fork(true);
                var copy=plan.Fork(true);var off=plan.Fork(false);
                float aim=w.requestX;
                queries.Before(s.frame,s.room,w.version,plan,body,q.goal,aim,d);
                var first=plan.Solve(body,q.goal,aim,d);
                var same=copy.Solve(body,q.goal,aim,d);
                var alt=off.Solve(body,q.goal,aim,d);
                queries.After(plan,first,copy,same,off,alt);
                if(!first.Equals(same))throw new InvalidDataException("forked movement differs");
                geometry.Clear();
                bool known=sensor.Exposures(s,geometry);
                var p=ReleaseAssessment.Evaluate(w.world,body,d,old.control,q.age,first,known?geometry:null,
                                                        q.issued,q.held,s.wallLeft,s.wallRight,s.ceiling);
                long us=(Timer.GetTimestamp()-started)*1000000L/Timer.Frequency;
                var m=first.first;
                proposals.WriteLine(String.Join("\t",origin,s.frame,s.room,w.version,q.source,q.target,q.goal,q.operation,q.age,
                    q.issued,q.held,Number(aim),known?1:0,known?geometry.hazardCount:-1,m.valid?1:0,first.complete?1:0,first.depth,
                    m.valid?m.edge.target:-1,m.valid?m.edge.op:-1,p.key,Number(m.departure),p.reason,plan.steps,us,
                    Format(p.kept),Format(p.updated)));
                return Submit(w,s,q,first,p,body,d,terminal);
            }
            static int Choose(Walk w,State s,int key,bool terminal){
                if(!Active)return key;
                if(s.frame!=tick++)throw new InvalidDataException("receipt ordering");
                if(!receipts.Pending&&((key&16)==0||(s.held&16)!=0||w.lastCommand!=s.frame))return key;
                long start=Timer.GetTimestamp();measured++;
                var r=Read(w,s,key);
                var verdict=receipts.Observe(r);
                if(verdict.reason!=MovementReceipt.End.None){
                    closed++;
                    flow.WriteLine(String.Join("\t","end",s.frame,verdict.prior,(int)verdict.reason,key,s.held,r.executed,0));
                }
                if(verdict.began){
                    begun++;
                    flow.WriteLine(String.Join("\t","new",s.frame,s.frame,0,key,s.held,r.executed,0));
                }
                int result=verdict.reason==MovementReceipt.End.Reconsider?Offer(w,s,r,verdict.prior,start,terminal):key;
                overhead+=Timer.GetTimestamp()-start;
                return result;
            }
            internal static void Close(){
                if(!Active)return;
                if(receipts.Pending){
                    flow.WriteLine(String.Join("\t","end",tick,receipts.Origin,(int)MovementReceipt.End.EndOfTrace,0,0,0,0));
                    closed++;
                }
                if(closed!=begun)throw new InvalidDataException("unfinished attempts");
                flow.WriteLine(String.Join("\t","total",tick,begun,offers,count,measured,Timer.Frequency,overhead));
                FinishChecks();
                flow.Dispose();hits.Dispose();proposals.Dispose();queries.Dispose();
                flow=hits=proposals=null;queries=null;receipts.Clear();
            }
        }
    }
}
