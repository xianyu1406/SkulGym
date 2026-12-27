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
            static StreamWriter motions,rooms;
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
                motions.WriteLine("tick\troom\tversion\tx\ty\tvx\tvy\twidth\theight\tground\tleft\tright\tceiling\tdash\tevade\tswap\tvisible\tfocused\theld\tmask\trequested\tgoalX\tgoalY\texact\tfrom\tto\tsource\ttarget\tmovement\tlaunch\tland\tage\tattempts\tblocked\tfacing\twhy\thead");
                rooms.WriteLine("tick\troom\tversion\tkind\tid\ttarget\tleft\tright\ty\tflags\tseconds\tpenalty");
                active=true;
            }
            internal static void Close(){
                if(motions!=null)motions.Dispose();
                if(rooms!=null)rooms.Dispose();
                motions=null;rooms=null;active=false;
            }
            static int Id(Floor f){return f==null?-1:f.id;}
            internal static void Graph(Walk w,State s){
                if(!active)return;
                w.version++;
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
                if(!requested&&s.frame%120!=0)return;
                var x=w.active;var a=w.Here(s.footX,s.footY);var g=requested?w.Target(w.requestX,w.requestY):null;
                motions.WriteLine(String.Join("\t",s.frame,s.room,w.version,F(s.footX),F(s.footY),F(s.vx),F(s.vy),F(s.halfWidth),
                    F(s.bodyHeight),s.grounded?1:0,s.wallLeft?1:0,s.wallRight?1:0,s.ceiling?1:0,s.dashReady?1:0,
                    s.evasion?1:0,s.swapReady?1:0,s.enemyCount,s.interacting,s.held,buttons,requested?1:0,
                    requested?F(w.requestX):"",requested?F(w.requestY):"",requested&&w.exact?1:0,Id(a),Id(g),
                    x==null?-1:x.a.id,x==null?-1:x.b.id,x==null?-1:x.op,x==null?"":F(x.from),x==null?"":F(x.to),
                    x==null?-1:s.frame-w.begin,w.attempts,w.blocked,s.facing,Clean(reason),Clean(s.skull)));
            }
        }
    }
}
