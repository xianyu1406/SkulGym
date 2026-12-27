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
        static string directory;
        static string Clean(string text){
            return (text??"").Replace('\t',' ').Replace('\r',' ').Replace('\n',' ');
        }
        static string Location(string stack){
            if(String.IsNullOrEmpty(stack))return "";
            int split=stack.IndexOfAny(new[]{'\r','\n'});
            string name=(split<0?stack:stack.Substring(0,split)).Trim();
            if(name.StartsWith("at ",StringComparison.Ordinal))name=name.Substring(3);
            int args=name.IndexOf('(');
            if(args>0)name=name.Substring(0,args);
            return name.Trim();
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
            Application.logMessageReceivedThreaded-=Message;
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
