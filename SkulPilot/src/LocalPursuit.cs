using System;
using System.IO;
using System.Text;
using Clock=System.Diagnostics.Stopwatch;

namespace SkulGym {
    internal sealed partial class Walk {
        // Run only in an isolated measurement with an explicit assignment.
        // A held or rejected proposal never updates the real game's actions.
        internal static class LocalPursuit {
            static readonly PursuitGate gate=new PursuitGate();
            static readonly ArrivalWindow solver=new ArrivalWindow();
            static readonly JointHorizon threats=new JointHorizon();
            static readonly EscapePlan sensor=new EscapePlan();
            static readonly DecisionCoin cut=new DecisionCoin();
            static ActivationHistory history;
            static BinaryWriter log;
            static bool interleave;
            static int ticks,offers,changes,permitted;
            static int version,place;
            static Walk owner;
            static MotionWorld world;
            internal static bool Active{get{return log!=null;}}
            static byte[] Input(string key,int limit){
                string text=Environment.GetEnvironmentVariable(key);
                if(String.IsNullOrEmpty(text)||text.Length>limit*2)throw new InvalidDataException("missing study input "+key);
                byte[] bytes=Convert.FromBase64String(text);
                if(bytes.Length>limit||Convert.ToBase64String(bytes)!=text)throw new InvalidDataException("bad study input "+key);
                return bytes;
            }
            internal static void Start(string dir,string mode){
                string run=Environment.GetEnvironmentVariable("GYM_PURSUIT");
                if(String.IsNullOrEmpty(run))return;
                if(Active||!ThreatTrace.Active||!JumpWitness.Active||!JointStudy.Active||mode!="control"||
                   (run!="observe"&&run!="random")||Environment.GetEnvironmentVariable("PILOT_EVIDENCE_ONLY")!="yes")
                    throw new InvalidOperationException("isolated pursuit study only");
                interleave=run=="random";
                var prior=Input("GYM_PURSUIT_COUNTS",8192);
                history=ActivationHistory.Load(new MemoryStream(prior));
                byte[] bits=interleave?Input("GYM_PURSUIT_ARMS",32):new byte[0];
                if(interleave){
                    if(bits.Length!=32)throw new InvalidDataException("experimental allocation size");
                    cut.Initialize(bits,24000);
                }else if(!String.IsNullOrEmpty(Environment.GetEnvironmentVariable("GYM_PURSUIT_ARMS")))
                    throw new InvalidDataException("observation carries a treatment");
                gate.Reset();sensor.Reset();world=null;owner=null;
                ticks=offers=changes=permitted=0;
                log=new BinaryWriter(new FileStream(Path.Combine(dir,"pursuit.bin"),FileMode.CreateNew,FileAccess.Write,FileShare.Read,65536));
                log.Write(Encoding.ASCII.GetBytes("SGSTUDY1"));log.Write(Clock.Frequency);
                log.Write(prior.Length);log.Write(prior);
                log.Write(bits.Length);log.Write(bits);
            }
            static void Scene(Walk w){
                if(world!=null&&w==owner&&place==w.room&&version==w.version)return;
                var surfaces=new MotionWorld.Deck[w.floors.Count];
                for(int i=0;i<surfaces.Length;i++){
                    var f=w.floors[i];if(f.id!=i)throw new InvalidDataException("floor index");
                    surfaces[i]=new MotionWorld.Deck(f.l,f.r,f.y,f.thin,f.pad,f.harm);
                }
                world=new MotionWorld(surfaces,w.geometry,w.spikes);
                owner=w;version=w.version;place=w.room;
            }
            static JointHorizon.Candidate Current(State s,int id,out bool registered){
                registered=false;var target=new JointHorizon.Candidate{id=id};
                if(s.enemyIds==null||s.enemies==null||s.enemyBoxes==null)return target;
                for(int i=0;i<s.enemyCount;i++)if(s.enemyIds[i]==id){
                    int m=13*i,n=4*i;var box=s.enemyBoxes;var v=s.enemies;
                    if(n+3>=box.Length||m+12>=v.Length)break;
                    registered=true;
                    target.x=.5f*(box[n]+box[n+2]);target.y=box[n+1];
                    target.half=.5f*(box[n+2]-box[n]);target.height=box[n+3]-box[n+1];
                    target.vx=v[m+2]/60;target.vy=v[m+3]/60;
                    target.hidden=v[m+12]!=0||v[m+4]<=0;
                    return target;
                }
                return target;
            }
            static void Dynamics(MotionFeedback.Dynamics d){
                log.Write(d.walk);log.Write(d.air);log.Write(d.launch);log.Write(d.g);log.Write(d.drop);log.Write(d.reach);
                log.Write(d.duration);log.Write(d.observedDash);log.Write(d.strides);log.Write(d.leaps);
            }
            static bool Ordinary(float dt){return Math.Abs(60f*dt-1f)<=.01f;}
            internal static int Decide(Walk w,State s,int command,bool end){
                if(!Active)return command;
                if(s.frame!=ticks||ticks>=24000)throw new InvalidOperationException("pursuit window");
                long start=Clock.GetTimestamp();
                var a=s.jumpEvidence;
                int id=ActionStudy.Actor(s.frame);
                bool mapped=s.room==w.room&&s.map==w.map;
                var floor=s.grounded&&mapped&&a.flags!=0?w.Here(s.footX,s.footY):null;
                int surface=floor==null?(s.grounded&&mapped&&a.flags!=0?-1:-2):floor.id;
                var live=Motor(s,surface);
                var d=w.motor.Estimate();
                int remaining=(a.flags&JumpWitness.AirObserved)!=0&&a.total>=0&&a.used>=0?Math.Max(0,a.total-a.used):-1;
                var now=new PursuitGate.Frame{tick=s.frame,room=s.room,version=w.version,epoch=a.epoch,actor=id,held=s.held,
                    surface=surface,ground=s.grounded,passable=floor!=null&&floor.thin,command=command,remaining=remaining,
                    form=s.skull,visible=(a.flags&JumpWitness.Read)!=0&&s.sampled==262143,ready=live.valid,
                    controllerChanged=s.transformed,active=a.active>0,events=a.groundJumps+a.airJumps+a.drops+a.other};
                var odds=history.Score((a.flags&JumpWitness.Blocked)!=0,s.actionType);
                var notice=gate.Advance(now,odds);
                long estimateCost=Clock.GetTimestamp()-start;
                bool offer=notice.state==PursuitGate.Status.Offer;
                long elapsed=0;
                var proposal=new ArrivalWindow.Outcome();
                if(offer){
                    offers++;
                    long timed=Clock.GetTimestamp();
                    var body=MotionWorld.From(live);if(remaining>=0)body.airLeft=remaining;
                    bool registered;
                    var target=Current(s,id,out registered);
                    threats.Clear();
                    bool visible=live.valid&&sensor.Exposures(s,threats);
                    bool haveScene=mapped&&w.floors!=null&&w.floors.Count>0;
                    if(haveScene)Scene(w);
                    var query=new ArrivalWindow.Input{body=body,physics=d,command=command,previous=s.held,kind=notice.kind,
                        counts=odds.count,probability=odds.chance,valid=live.valid,controllerChanged=s.transformed,
                        evading=s.evasion,registered=registered,hazardsKnown=visible,reach=1.16f,target=target};
                    proposal=solver.Compare(query,haveScene?world:null,threats);
                    elapsed=Clock.GetTimestamp()-timed;
                }
                // Preserve every active command and earlier change of intent.
                // A quiet observation with a known normal step may authorize
                // a proposal, never the experiment's random bit by itself.
                bool unchanged=StageSignals.Unchanged(command);
                bool clear=String.IsNullOrEmpty(s.actionType);
                bool normal=(s.characterRates.mask&4)!=0&&Ordinary(s.dt)&&Ordinary(s.unityDt)&&Ordinary(s.characterRates.animation.elapsed);
                bool allowed=offer&&proposal.suggested&&!end&&clear&&normal&&unchanged;
                if(allowed)permitted++;
                var draw=new DecisionCoin.Result{index=-1,arm=-1,nextTick=0};
                if(interleave)draw=cut.Observe(s.frame,allowed);
                int sent=command;
                if(draw.eligible&&draw.arm==1){
                    if(!allowed||(command&~3)!=0||proposal.key!=(command|(notice.kind==ArrivalWindow.Down?24:16)))
                        throw new InvalidDataException("unsafe pursuit change");
                    sent=proposal.key;changes++;
                }
                log.Write(s.frame);log.Write((int)notice.state);log.Write(notice.origin);log.Write(notice.age);
                log.Write(notice.kind);log.Write(notice.newEdge);log.Write(odds.chance);log.Write(odds.count);log.Write(estimateCost);
                Dynamics(d);
                if(offer)WindowJournal.Result(log,proposal,elapsed,solver);
                log.Write(command);log.Write(sent);
                log.Write((unchanged?1:0)|(clear?2:0)|(normal?4:0)|(end?8:0)|(allowed?16:0)|(draw.eligible?32:0));
                log.Write(draw.index);log.Write(draw.arm);log.Write(draw.nextTick);
                ticks++;
                return sent;
            }
            internal static void Close(){
                if(!Active)return;
                log.Write(-1);log.Write(ticks);log.Write(offers);log.Write(permitted);log.Write(changes);
                log.Write(interleave?cut.Consumed:0);
                log.Dispose();log=null;owner=null;world=null;history=null;gate.Reset();
            }
        }
    }
}
