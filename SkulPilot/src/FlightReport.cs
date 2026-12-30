using System;
using System.IO;
using Clock=System.Diagnostics.Stopwatch;
using Window=SkulGym.ObservedFlight;
using Phase=SkulGym.ObservedFlight.Signal;
using Mark=SkulGym.ObservedFlight.Boundary;
using Ask=SkulGym.AirCourse.Observation;

namespace SkulGym {
    internal sealed partial class Walk {
        // Diagnostics only, after the normal policy has returned its complete button state.
        // All copied geometry and all solver state are private to this reader.
        internal static class FlightReport {
            static BinaryWriter stream;
            static Window.Scope scope;
            static Window reader;
            static Mark mark;
            static Ask request;
            static int layout,scene;
            static MotionWorld terrain;
            static ContactPlanner.Link[][] connections;
            static long spent,graphTicks,pending;
            static int graphs;
            internal static void Start(string folder){
                string setting=Environment.GetEnvironmentVariable("GYM_FLIGHT_REPORT");
                if(String.IsNullOrEmpty(setting))return;
                if(stream!=null||setting!="observe"||!NativeSlot.Enabled||!ThreatTrace.Active||
                   !JumpWitness.Active||!ReleaseStudy.Active||!GroundSurvey.Active||
                   !UnityEngine.Application.isBatchMode||
                   UnityEngine.SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Null||
                   Environment.GetEnvironmentVariable("PILOT_EVIDENCE_ONLY")!="yes"||
                   Environment.GetEnvironmentVariable("GYM_RELEASE_CAPTURE")!="observe"||
                   !String.IsNullOrEmpty(Environment.GetEnvironmentVariable("GYM_RELEASE_SEAT")))
                    throw new InvalidOperationException("dedicated passive observer required");
                stream=new BinaryWriter(new FileStream(Path.Combine(folder,"flight-study.bin"),
                       FileMode.CreateNew,FileAccess.Write,FileShare.Read,65536));
                stream.Write(System.Text.Encoding.ASCII.GetBytes("SGFLST01"));stream.Write(Clock.Frequency);
                reader=new Window();scope=new Window.Scope();
                mark=new Mark{tick=-1};request=new Ask();
                layout=scene=-1;spent=graphTicks=pending=0;graphs=0;
            }
            static float[] Snapshot(float[] v){return v==null?null:(float[])v.Clone();}
            internal static void Map(Walk w,State s){
                if(stream==null)return;
                long begin=Clock.GetTimestamp();
                var decks=new MotionWorld.Deck[w.floors.Count];
                var links=new ContactPlanner.Link[w.floors.Count][];
                for(int i=0;i<decks.Length;i++){
                    var a=w.floors[i];
                    if(i!=a.id)throw new InvalidDataException("support order");
                    decks[i]=new MotionWorld.Deck(a.l,a.r,a.y,a.thin,a.pad,a.harm);
                    int n=w.edges==null||i>=w.edges.Length||w.edges[i]==null?0:w.edges[i].Count;
                    links[i]=new ContactPlanner.Link[n];
                    for(int j=0;j<n;j++){
                        var e=w.edges[i][j];float extra;
                        w.avoid.TryGetValue(e.Key,out extra);
                        float rise=e.b.y-a.y;
                        float ideal=Math.Abs(e.from-e.to)*.13f+(e.op==1?(rise>2.27f?.91f:.59f):.32f)+
                            .035f*Math.Max(0,a.y-e.b.y);
                        float price=Math.Max(0,e.seconds-ideal)+extra;
                        if(e.b.harm)price+=15;
                        links[i][j]=new ContactPlanner.Link(i,e.b.id,e.op,e.from,e.to,60*Math.Max(0,price),j);
                    }
                }
                terrain=new MotionWorld(decks,Snapshot(s.segments),Snapshot(s.spikes));
                connections=links;layout=w.version;scene=s.room;
                graphTicks+=Clock.GetTimestamp()-begin;graphs++;
            }
            internal static void Capture(Walk w,State s,int key,int goal){
                if(stream==null)return;
                long t=Clock.GetTimestamp();
                if(mark.tick>=s.frame)throw new InvalidDataException("duplicate observation");
                var route=w.active;
                var signal=new Mark{tick=s.frame,room=s.room,version=w.version,present=true,form=s.skull,
                    actor=ActionStudy.Actor(s.frame),fought=ActionStudy.Fought(s.frame),
                    issued=key,held=s.held,stage=w.solverTick==s.frame?w.solverStage:-1,goal=goal,
                    source=route==null?-1:route.a.id,target=route==null?-1:route.b.id};
                var raw=Motor(s,-1);
                var j=s.jumpEvidence;
                int required=JumpWitness.Valid|JumpWitness.Read;
                int blocked=JumpWitness.Blocked|JumpWitness.Bound|JumpWitness.Ignore;
                signal.eligible=raw.valid&&!raw.ground&&!raw.dashing&&(j.flags&required)==required&&
                    (j.flags&blocked)==0&&key>=0&&key<=2&&w.requestTick==s.frame&&
                    w.room==s.room&&w.map==s.map&&w.version==layout&&s.room==scene&&
                    goal>=0&&signal.source>=0&&signal.target>=0&&!String.IsNullOrEmpty(s.skull);
                if(signal.eligible){
                    if(terrain==null||signal.target>=terrain.decks.Length||signal.source>=terrain.decks.Length||
                        goal>=terrain.decks.Length)throw new InvalidDataException("unmatched geometry");
                    bool jump=(j.flags&JumpWitness.AirObserved)!=0&&j.used>=0&&j.total>j.used&&
                        !s.ceiling&&(s.held&16)==0;
                    request=new Ask{world=terrain,links=connections,body=MotionWorld.From(raw),model=w.motor.Estimate(),
                        original=signal.target,goal=goal,held=s.held,incoming=key,originalX=route.to,goalX=w.requestX,
                        jump=jump,dash=s.dashReady&&(s.held&32)==0};
                }
                mark=signal;
                pending=Clock.GetTimestamp()-t;
            }
            internal static void Observe(int tick,int room,int issued,JointHorizon warnings,bool collected){
                if(stream==null)return;
                long t=Clock.GetTimestamp();
                Mark x=mark.tick==tick?mark:new Mark{tick=tick,room=room,issued=issued,stage=-1,version=-1};
                if(x.room!=room||x.issued!=issued)throw new InvalidDataException("controller changed");
                Phase code=scope.Advance(x);
                var b=stream;
                b.Write(tick);b.Write(room);b.Write(x.version);b.Write(issued);b.Write(x.stage);
                b.Write((int)code);b.Write(scope.age);
                if(code==Phase.Open||code==Phase.Continue){
                    var q=request;q.warnings=warnings;q.known=collected;
                    reader.Measure(b,x,q,code==Phase.Continue,scope.verified);
                }
                long elapsed=Clock.GetTimestamp()-t+pending;
                b.Write(elapsed);spent+=elapsed;pending=0;
                if(b.BaseStream.Position>8L*1024*1024)throw new InvalidDataException("observation budget");
            }
            internal static void Close(){
                if(stream==null)return;
                stream.Write(-1);stream.Write(scope.frames);stream.Write(scope.windows);stream.Write(scope.samples);
                stream.Write(graphs);stream.Write(graphTicks);stream.Write(spent);
                stream.Dispose();stream=null;
                scope=null;reader=null;terrain=null;connections=null;
                request=new Ask();mark=new Mark{tick=-1};
            }
        }
    }
}
