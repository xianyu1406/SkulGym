// Timestamp exceptions in a private observation build without changing how
// errors are handled. The event callback never reads Unity objects.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Threading;
using UnityEngine;

namespace SkulGym {
    internal static class EventReceipt {
        struct Signal {
            public long time;
            public int tick,done,room,frame,bosses,enemies,key,thread;
            public float health;
            public string phase,chapter,map,skull,actor,top,kind;
        }
        static Signal last;
        static readonly object guard=new object();
        static readonly List<Signal> records=new List<Signal>();
        static volatile bool active;
        static int dropped,main;
        static long origin;
        internal static bool Active {get{return active;}}
        internal static long Offset {get{return Stopwatch.GetTimestamp()-origin;}}
        static string directory;
        static string Clean(string text){
            return (text??"").Replace('\t',' ').Replace('\r',' ').Replace('\n',' ');
        }
        static string Location(string stack){
            if(String.IsNullOrEmpty(stack))return "";
            foreach(string part in stack.Split('\n')){
                string s=part.Trim();
                if(s.StartsWith("at ",StringComparison.Ordinal))s=s.Substring(3);
                if(s.StartsWith("(wrapper managed-to-native)",StringComparison.Ordinal))continue;
                int args=s.IndexOf('(');
                if(args>0)return s.Substring(0,args).Trim();
                if(s.Length>0)return s;
            }
            return "";
        }
        static StreamWriter timeline;
        static bool lastBlocked,lastDialog,seen;
        static int lastRoom,count;
        static string lastMap;
        internal static void Mark(string what,int tick,int room,int pending){
            if(!active)return;
            long at=Stopwatch.GetTimestamp()-origin;
            timeline.WriteLine(String.Join("\t",at,what,tick,room,pending,seen?(lastBlocked?1:0):-1,
                seen?(lastDialog?1:0):-1,Clean(lastMap),count,last.tick,last.done,last.key));
        }
        internal static void Observe(State s,int pending){
            if(!active)return;
            bool changed=!seen||lastRoom!=s.room||lastBlocked!=s.blocked||lastDialog!=s.dialogue||lastMap!=s.map;
            lastBlocked=s.blocked;lastDialog=s.dialogue;lastRoom=s.room;lastMap=s.map;seen=true;
            count++;
            if(changed||s.frame%120==0)Mark("observation",s.frame,s.room,pending);
        }
        static void Message(string message,string stackTrace,LogType type){
            if(!active || (type!=LogType.Exception && type!=LogType.Assert))return;
            lock(guard){
                if(!active)return;
                if(records.Count>=2048){dropped++;return;}
                Signal sample=last;
                sample.time=Stopwatch.GetTimestamp()-origin;
                sample.top=Location(stackTrace);sample.kind=type.ToString();
                sample.thread=Thread.CurrentThread.ManagedThreadId;
                records.Add(sample);
            }
        }
        internal static void Start(){
            if(active||!NativeSlot.Enabled||!Application.isBatchMode||
               SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Null||
               Environment.GetEnvironmentVariable("PILOT_EVIDENCE_ONLY")!="yes")
                throw new InvalidOperationException("Private telemetry required");
            directory=Environment.GetEnvironmentVariable("PILOT_LOG");
            if(String.IsNullOrEmpty(directory)||!Path.IsPathRooted(directory))
                throw new InvalidOperationException("Missing session");
            timeline=new StreamWriter(new FileStream(Path.Combine(directory,"transition-watch.tsv"),
                 FileMode.CreateNew,FileAccess.Write,FileShare.Read),new System.Text.UTF8Encoding(false),65536);
            timeline.WriteLine("offset\tkind\ttick\troom\tpending\tblocked\tdialogue\tmap\tobservations\tlast_tick\tdone\tbutton");
            count=0;seen=false;lastMap="";
            main=Thread.CurrentThread.ManagedThreadId;origin=Stopwatch.GetTimestamp();
            last=new Signal{phase="resume",tick=-1,frame=-1,room=-1};
            active=true;Application.logMessageReceivedThreaded+=Message;
        }
        internal static void Command(string op){
            if(active)lock(guard)last.phase=op;
        }
        internal static void Issued(State state,int mask){
            if(!active)return;
            lock(guard){
                last.tick=state.frame;last.frame=state.unityFrame;
                last.phase="action";last.room=state.room;
                last.chapter=state.chapter;last.map=state.map;last.bosses=state.bossKills;
                last.health=state.hp;last.enemies=state.enemyCount;
                last.skull=state.skull;last.actor=state.enemyNames!=null&&state.enemyNames.Length>0?state.enemyNames[0]:"";
                last.key=mask;
            }
        }
        internal static void Completed(int count){
            if(active)lock(guard){last.done=count;last.phase="after";}
        }
        internal static void Finish(){
            if(!active)return;
            Mark("close",last.done,lastRoom,-1);
            Application.logMessageReceivedThreaded-=Message;
            timeline.Dispose();timeline=null;
            lock(guard){
                active=false;
                using(var output=new StreamWriter(File.Open(Path.Combine(directory,"events.tsv"),FileMode.CreateNew))){
                    output.WriteLine("offset\tphase\ttick\tcompleted\tunity\troom\tchapter\tmap\tbosses\tvisible\thealth\tskull\tfirst_visible\tbutton\tthread\tkind\tmethod");
                    foreach(var x in records)
                        output.WriteLine(String.Join("\t",x.time,Clean(x.phase),x.tick,x.done,x.frame,x.room,Clean(x.chapter),Clean(x.map),
                            x.bosses,x.enemies,x.health.ToString("R",CultureInfo.InvariantCulture),Clean(x.skull),Clean(x.actor),x.key,x.thread,x.kind,Clean(x.top)));
                }
                using(var output=new StreamWriter(File.Open(Path.Combine(directory,"events.count"),FileMode.CreateNew)))
                    output.WriteLine(String.Join("\t",Stopwatch.Frequency,main,last.done,records.Count,dropped));
            }
        }
    }
}
