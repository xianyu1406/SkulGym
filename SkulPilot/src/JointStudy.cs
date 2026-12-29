using System;
using System.IO;
using Clock=System.Diagnostics.Stopwatch;

namespace SkulGym {
    internal sealed partial class Walk {
        // A private recorder. No return value reaches the planner.
        internal static class JointStudy {
            static JointTape tape;
            static StreamWriter index,credits;
            static readonly JointHorizon model=new JointHorizon();
            static readonly EscapePlan copy=new EscapePlan();
            static readonly StrikeLedger ledger=new StrikeLedger();
            static int current=-1,asked=-1,last=-1,choice,room,version,recorded=-1;
            static long began;
            static bool capture;
            static MotionWorld scene;
            static Walk owner;
            internal static bool Active {get{return tape!=null;}}
            internal static void Start(string folder){
                string mode=Environment.GetEnvironmentVariable("GYM_JOINT_STUDY");
                if(String.IsNullOrEmpty(mode))return;
                if(mode!="observe"||Active||!ActionOutcome.Enabled||!ActionStudy.Active||LiftStudy.Apply)
                    throw new InvalidOperationException("joint observation requires final action receipts");
                tape=new JointTape(new FileStream(Path.Combine(folder,"joint-inputs.bin"),FileMode.CreateNew,FileAccess.Write,FileShare.Read,65536));
                index=Writer(folder,"joint-coverage.tsv");
                credits=Writer(folder,"joint-strikes.tsv");
                index.WriteLine("tick\troom\tversion\tform\tvalid\tasked\tseen\tcandidates\tselected\tcapture\treason\tfinal\tfought\tactor\tarmed\ttrials\tlanded\twork\thz");
                credits.WriteLine("start\tsettled\troom\tform\tactor\tissued\tfirst\tvictim\tbefore\thits\tvalid\tlanded\tconfirmed\tambiguous\treason");
                ledger.Reset();model.Clear();copy.Reset();
                last=asked=current=recorded=-1;capture=false;scene=null;owner=null;
            }
            static StreamWriter Writer(string dir,string name){
                return new StreamWriter(new FileStream(Path.Combine(dir,name),FileMode.CreateNew,FileAccess.Write,FileShare.Read,32768));
            }
            static int B(bool flag){return flag?1:0;}
            static string Tag(string name){return (name??"").Replace('\t',' ').Replace('\r',' ').Replace('\n',' ');}
            static void Settle(StrikeLedger.Receipt r){
                credits.WriteLine(String.Join("\t",r.start,r.settled,r.room,Tag(r.form),r.actor,r.issued,r.first,r.victim,r.before,r.hits,
                    B(r.valid),B(r.landed),B(r.confirmed),B(r.ambiguous),r.reason));
            }
            internal static void End(){
                if(!Active)return;
                if(!ledger.Available)Settle(ledger.Finish(last+1,"end"));
                tape.Dispose();index.Dispose();credits.Dispose();
                tape=null;index=credits=null;scene=null;owner=null;
            }
            static bool Ready(State s){
                return s.sampled==262143&&s.hasCollider&&!s.blocked&&!s.dialogue&&!s.transformed&&s.hp>0&&!String.IsNullOrEmpty(s.skull);
            }
            internal static void StartTick(State s){
                if(!Active)return;
                long ts=Clock.GetTimestamp();
                if(s.frame<=last)throw new InvalidOperationException("joint ordering");
                StrikeLedger.Receipt row;
                if(ledger.Advance(s.frame,s.room,s.skull,s.held,Ready(s),out row)==StrikeLedger.State.Settled)Settle(row);
                current=s.frame;asked=-1;choice=0;seen=0;recorded=-1;reason="none";capture=false;model.Clear();
                began=Clock.GetTimestamp()-ts;
            }
            internal static void Impact(int victim,double amount){
                if(!Active)return;
                ledger.Impact(last,victim,amount);
            }
            internal static void Reset(State s){
                if(!Active)return;
                if(asked==s.frame||current!=s.frame)throw new InvalidOperationException("duplicate ranker");
                asked=s.frame;reason="empty";
                capture=Ready(s)&&!s.evasion&&s.frame%6==0;
            }
            static string reason;
            static int seen;
            internal static void Candidate(State s,int i,float prior,float gapX,float gapY,Floor deck,float x,float y,float width,float height){
                if(!Active)return;
                seen++;if(!capture)return;
                int k=13*i;
                model.Add(new JointHorizon.Candidate{id=s.enemyIds[i],slot=i,deck=deck==null?-1:deck.id,
                    x=x,y=y,vx=s.enemies[k+2]/60,vy=s.enemies[k+3]/60,half=.5f*width,height=height,
                    gapX=gapX,gapY=gapY,prior=prior,hidden=s.enemies[k+12]!=0});
            }
            internal static void Invalidate(Walk w){
                if(w==owner){scene=null;owner=null;}
            }
            static void Geometry(Walk w){
                if(scene!=null&&owner==w&&room==w.room&&version==w.version)return;
                var decks=new MotionWorld.Deck[w.floors.Count];
                for(int i=0;i<decks.Length;i++){
                    var a=w.floors[i];
                    if(a.id!=i)throw new InvalidOperationException("deck order");
                    decks[i]=new MotionWorld.Deck(a.l,a.r,a.y,a.thin,a.pad,a.harm);
                }
                scene=new MotionWorld(decks,w.geometry,w.spikes);
                owner=w;room=w.room;version=w.version;
                tape.Scene(room,version,scene,w.geometry,w.spikes);
            }
            internal static void Propose(Walk w,State s,int winner,int prior,float range){
                if(!Active||winner<0)return;
                choice=s.enemyIds[winner];reason="sample";
                if(!Ready(s)){reason="state";return;}
                if(s.evasion){reason="dashing";return;}
                if(!capture)return;
                long ts=Clock.GetTimestamp();
                try{
                    if(model.overflow){reason="targets";return;}
                    if(w.room!=s.room||w.map!=s.map||w.floors.Count==0){reason="scene";return;}
                    var support=s.grounded?w.Here(s.footX,s.footY,.5f):null;
                    if(s.grounded&&support==null){reason="missing_floor";return;}
                    var m=Motor(s,support==null?-1:support.id);
                    if(!m.valid){reason="motor";return;}
                    int original=-1;
                    for(int j=0;j<model.targetCount;j++)if(model.targets[j].slot==winner)original=j;
                    if(original<0)throw new InvalidOperationException("missing actor");
                    if(!copy.Exposures(s,model)){reason="hazards";return;}
                    Geometry(w);
                    int n,h;ledger.Recall(s.skull,out n,out h);
                    var b=MotionWorld.From(m);
                    // A held jump or dash cannot be replayed as a second edge.
                    if((prior&32)!=0)b.canDash=false;
                    bool allowJump=JumpWitness.Propose(s,prior,ref b.airLeft);
                    var q=new JointHorizon.Context{body=b,dynamics=w.motor.Estimate(),health=s.hp,shield=Math.Max(0,s.shield),
                        reach=range,trials=n,landed=h,canJump=allowJump,
                        protectedSteps=0,dashSafety=Math.Max(0,Pilot.DodgeSpan(s)-1),attackDelay=(prior&64)!=0?1:0};
                    long t=Clock.GetTimestamp();
                    var r=model.Propose(q,scene,original);
                    long dt=Clock.GetTimestamp()-t;
                    tape.Decision(s.frame,s.room,w.version,Tag(m.form),prior,original,q,model,r,dt);
                    Nomination.Consider(s.frame,s.room,w.version,model,scene,q,original,r);
                    recorded=s.frame;reason=r.valid?"observed":"invalid";
                }finally{began+=Clock.GetTimestamp()-ts;}
            }
            internal static void Final(Walk w,State s,int prior,int key){
                if(!Active)return;
                if(s.frame!=current||s.frame<=last)throw new InvalidOperationException("ordering");
                last=s.frame;
                if(JumpWitness.Active&&s.grounded&&s.jumpEvidence.flags!=0&&w.room==s.room&&w.map==s.map){
                    long before=Clock.GetTimestamp();
                    var floor=w.Here(s.footX,s.footY);
                    s.jumpEvidence.surface=floor==null?-1:floor.id;
                    if(floor!=null){
                        s.jumpEvidence.features=(floor.thin?1:0)|(floor.harm?2:0)|(floor.pad?4:0);
                        s.jumpEvidence.left=floor.l;s.jumpEvidence.right=floor.r;s.jumpEvidence.top=floor.y;
                    }
                    s.jumpEvidence.cost+=Clock.GetTimestamp()-before;
                }
                int actor=ActionStudy.Actor(s.frame),n,h;
                bool valid=Ready(s);
                ledger.Recall(s.skull,out n,out h);
                bool opened=ledger.Offer(s.frame,s.room,s.skull,actor,prior,key,valid);
                index.WriteLine(String.Join("\t",s.frame,s.room,w.version,Tag(s.skull),B(valid),B(asked==s.frame),seen,
                    model.targetCount,choice,B(recorded==s.frame),reason,key,B(ActionStudy.Fought(s.frame)),actor,B(opened),n,h,began,Clock.Frequency));
            }
        }
    }
}
