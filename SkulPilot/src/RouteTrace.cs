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
            static StreamWriter motions,rooms,geometry,prices;
            static int followUntil;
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
                motions=Open(folder,"steering.tsv");rooms=Open(folder,"graph.tsv");
                prices=Open(folder,"opportunity.tsv");
                prices.WriteLine("tick\troom\tobject\tx\ty\tgoalX\tgoalY\tstep\tcostRate\tcontact\tgain\textra\tdelay\topportunity\texposure\tdefer");
                geometry=Open(folder,"geometry.tsv");
                geometry.WriteLine("tick\troom\tversion\tshape\ta\tb\tc\td");
                followUntil=-1;
                motions.WriteLine("tick\troom\tversion\tx\ty\tvx\tvy\twidth\theight\tground\tleft\tright\tceiling\tdash\tevade\tswap\tvisible\tfocused\theld\tmask\trequested\tgoalX\tgoalY\texact\tfrom\tto\tsource\ttarget\tmovement\tlaunch\tland\tage\tattempts\tblocked\tfacing\twhy\thead\tsampled\tair\tjump\tdt\taction\tinputLock\tactorReady\troll\tnominal\tproposals\tselected\ttouchdowns\tdamageTaken\tkills\tstateRoom\tstateMap\tcoins\tshownHp\tplanStage\tdepth\tchoice\tshots\tmodelSteps\tsolveMicroseconds\terror\tproposedMask\tguided\tpredictedTicks\tsecond\tboost\tdelay\tgraphSolves\tmodelDenied\tchance\tdeferred\tdidDepart\tstill\tunconfirmed\tretryCount\tcancelLaunch");
                rooms.WriteLine("tick\troom\tversion\tkind\tid\ttarget\tleft\tright\ty\tflags\tseconds\tpenalty");
                active=true;
            }
            internal static void Price(State s,TripBudget.Quote q,int id,float x,float y,float step,float rate,bool popup){
                if(!active)return;
                prices.WriteLine(String.Join("\t",s.frame,s.room,id,F(s.footX),F(s.footY),F(x),F(y),F(step),F(rate),
                    popup?1:0,F(q.gain),F(q.extra),F(q.delay),F(q.opportunity),F(q.exposure),q.defer?1:0));
            }
            internal static void Close(){
                if(prices!=null)prices.Dispose();
                prices=null;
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
                if(requested)followUntil=s.frame+120;
                if(s.frame>followUntil&&s.frame%120!=0)return;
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
                    F(w.departure.Chance),w.departure.Waiting?1:0,w.departure.Departed?1:0,w.departure.Stayed?1:0,
                    w.departure.Unconfirmed?1:0,w.departure.Consecutive,w.launchReturned?1:0));
            }
        }
    }
}
