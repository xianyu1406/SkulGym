using System;
using System.IO;
using System.Text;

namespace SkulGym {
    internal sealed partial class Walk {
        internal static partial class ReleaseStudy {
            // One registered action, never a replay loop. No write to the
            // character, engine clock, cooldown, save or physics state.
            static BinaryWriter buttons;
            static StreamWriter outcome;
            static int submitted,finished,totalOffers;
            static bool armed,enabled,considered;
            static MovementReceipt.Observation trigger;
            static ContactPlanner.Plan selection;
            static Hop firstEdge;
            static MotionWorld.Body predicted;
            static int expectedDrops,expectedKey;
            static void BeginChecks(string dir,string mode){
                submitted=finished=totalOffers=0;armed=enabled=considered=false;firstEdge=null;
                trigger=new MovementReceipt.Observation();selection=new ContactPlanner.Plan();
                if(mode=="observe")return;
                if(mode!="single"||Environment.GetEnvironmentVariable("GYM_RELEASE_SEAT")!="one-confirmed-request")
                    throw new InvalidOperationException("unregistered assignment");
                string treatment=Environment.GetEnvironmentVariable("GYM_RELEASE_TREATMENT");
                if(treatment!="hold"&&treatment!="commit")
                    throw new InvalidDataException("unassigned decision");
                enabled=treatment=="commit";
                using(var status=new BinaryWriter(new FileStream(Path.Combine(dir,"release-arm.bin"),
                      FileMode.CreateNew,FileAccess.Write,FileShare.Read))){
                    status.Write(Encoding.ASCII.GetBytes("SGARM001"));status.Write(enabled);
                }
                buttons=new BinaryWriter(new FileStream(Path.Combine(dir,"release-keys.bin"),
                    FileMode.CreateNew,FileAccess.Write,FileShare.Read,65536));
                buttons.Write(Encoding.ASCII.GetBytes("SGONE001"));
                outcome=Tab(dir,"release-response.tsv",
                    "kind\ttick\treference\tbase\tissued\tprior\tflag\tdrops\tevents\tair\tadopted\treason");
            }
            internal static int Select(Walk w,State s,int key,bool terminal){
                int actual=Choose(w,s,key,terminal);
                if(buttons!=null){
                    buttons.Write(s.frame);buttons.Write(key);buttons.Write(actual);buttons.Write(terminal);
                }
                return actual;
            }
            static string Disposition(int tick,int op,int key,bool terminal,bool used,ReleaseAssessment.Result v){
                if(terminal)return "terminal";
                if(used)return "used";
                if(tick+120>=24000)return "short";
                if(op!=2)return "separate_motion";
                if(v.reason!="review")return v.reason;
                if((key&~D)!=0)return "other_direction";
                if(v.kept.leave>=0)return "old_motion";
                if(v.key!=(D|J)||v.updated.first!=v.key)return "different_key";
                return "ready";
            }
            internal static bool Eligible(int tick,int op,int key,bool terminal,bool used,ReleaseAssessment.Result v){
                return !terminal&&!used&&tick+120<24000&&op==2&&(key==0||key==D)&&
                    v.reason=="review"&&v.kept.leave<0&&v.key==(D|J)&&v.updated.first==v.key;
            }
            static int Submit(Walk w,State s,MovementReceipt.Observation current,ContactPlanner.Plan plan,
                              ReleaseAssessment.Result decision,MotionWorld.Body b,MotionFeedback.Dynamics d,bool terminal){
                int before=current.issued;
                if(buttons==null)return before;
                totalOffers++;
                bool available=Eligible(s.frame,current.operation,before,terminal,considered,decision);
                string reason=Disposition(s.frame,current.operation,before,terminal,considered,decision);
                if(available!=(reason=="ready"))throw new InvalidDataException("eligibility mismatch");
                if(available)considered=true;
                bool ok=available&&enabled;
                string why=available?(enabled?"commit":"hold"):reason;
                if(available){
                    if(armed||!current.readable||!current.grounded||!current.canStart||!current.quiet||
                       !current.priorReleased||!current.OwnsRoute||current.floor!=current.source||
                       (before&~(L|R|D))!=0||(current.held&J)!=0||s.hp<=0||!plan.complete||
                       !plan.first.valid||plan.first.edge.target!=current.target||decision.updated.deck!=current.target||
                       decision.updated.warnings!=0||decision.updated.roof+decision.updated.exposed+decision.updated.wall!=0||
                       !w.world.decks[current.floor].thin||w.active==null||!w.active.guided)
                        throw new InvalidDataException("invalid movement transition");
                    // Check the same candidate on a local body in both treatments.
                    int desired=decision.key;
                    var moved=b;
                    w.world.Step(ref moved,d,desired);
                    if(!moved.dropped)throw new InvalidDataException("non-drop proposed");
                    if(ok){
                        trigger=current;selection=plan;firstEdge=w.active;expectedDrops=s.jumpEvidence.drops;
                        expectedKey=desired;predicted=moved;submitted++;armed=true;
                    }
                }
                outcome.WriteLine(String.Join("\t","choice",s.frame,s.frame,before,ok?expectedKey:before,s.held,ok?1:0,
                    s.jumpEvidence.drops,current.executed,s.grounded?0:1,0,why));
                return ok?expectedKey:before;
            }
            internal static void Acknowledge(Walk w,State s,int last){
                if(!armed)return;
                armed=false;finished++;
                var ev=s.jumpEvidence;
                int total=ev.groundJumps+ev.airJumps+ev.drops+ev.other;
                bool read=last==expectedKey&&s.held==expectedKey&&s.sampled==262143;
                bool same=s.frame==trigger.tick+1&&s.room==trigger.room&&w.room==trigger.room&&s.map==w.map&&
                          w.version==trigger.graph&&s.playerId==trigger.actor&&s.skull==trigger.form&&
                          ev.epoch==trigger.generation&&!s.transformed;
                bool physical=total==trigger.executed+1&&ev.drops==expectedDrops+1&&!s.grounded;
                bool owned=ReferenceEquals(w.active,firstEdge)&&w.active!=null&&w.active.guided&&
                           w.active.a.id==trigger.source&&w.active.b.id==trigger.target;
                bool usable=Motor(s,-1).valid&&(ev.flags&JumpWitness.Read)!=0;
                bool adopt=read&&same&&physical&&owned&&usable;
                if(adopt){
                    // Only the controller's private suffix changes, and only
                    // once the native event is visible on the next observation.
                    var m=selection.first;
                    w.active=new Hop{a=firstEdge.a,b=firstEdge.b,from=m.departure,to=m.aim,
                        op=m.edge.op,guided=true,control=m};
                    w.plan=selection;w.planHead=s.skull;w.planWidth=s.halfWidth;w.planHeight=s.bodyHeight;
                    w.begin=trigger.tick;w.plannedAt=-1000;w.lastCommand=trigger.tick;
                    w.nextRepair=trigger.tick+6;w.phaseMask=expectedKey;
                    w.expectedFoot=predicted;w.expectedAt=s.frame;
                    w.jumpAt=trigger.tick;w.lastDrop=trigger.tick;
                }
                outcome.WriteLine(String.Join("\t","next",s.frame,trigger.tick,trigger.issued,expectedKey,s.held,read?1:0,
                    ev.drops,total,s.grounded?0:1,adopt?1:0,!read?"readback":!same?"change":
                    !physical?"not_confirmed":!owned?"lost":!usable?"unavailable":"adopted"));
                firstEdge=null;
            }
            static void FinishChecks(){
                if(buttons==null)return;
                if(armed){
                    outcome.WriteLine(String.Join("\t","cut",tick,trigger.tick,trigger.issued,expectedKey,0,0,0,0,0,0,"end"));
                    armed=false;firstEdge=null;
                }
                buttons.Write(-1);buttons.Write(tick);buttons.Write(totalOffers);buttons.Write(submitted);buttons.Write(finished);
                outcome.Dispose();buttons.Dispose();buttons=null;outcome=null;
            }
        }
    }
}
