using System;
using System.Collections.Generic;
using System.IO;
using System.Diagnostics;
using UnityEngine.LowLevel;
namespace SkulGym {
    // Time the existing Unity stages; never replace or remove an update function.
    internal static class LoopProbe {
        static readonly string option=Environment.GetEnvironmentVariable("LAB_LOOP");
        static string path;
        static PlayerLoopSystem original;
        static bool inUse,record;
        static int count,prior=-1;
        static long last;
        static long[] elapsed,samples,maximum;
        static List<string> names=new List<string>();
        struct Measure {}
        static void Split(int next){
            if(!record)return;
            long now=Stopwatch.GetTimestamp();
            if(prior>=0){
                long span=now-last;
                elapsed[prior]+=span;samples[prior]++;
                if(maximum[prior]<span)maximum[prior]=span;
            }
            prior=next;last=now;
        }
        static PlayerLoopSystem Marker(int next){
            return new PlayerLoopSystem{type=typeof(Measure),updateDelegate=delegate(){Split(next);}};
        }
        static bool Same(PlayerLoopSystem a,PlayerLoopSystem b){
            if(a.type!=b.type||a.updateFunction!=b.updateFunction||a.loopConditionFunction!=b.loopConditionFunction||a.updateDelegate!=b.updateDelegate)return false;
            var x=a.subSystemList;var y=b.subSystemList;
            if(x==null||y==null)return x==y;
            int j=0;
            foreach(var item in y){
                if(item.type==typeof(Measure))continue;
                if(j==x.Length||!Same(x[j++],item))return false;
            }
            return j==x.Length;
        }
        internal static void Start(string root,int index){
            if(option!="1")return;
            path=Path.Combine(root,"loop-"+index.ToString("D3")+".tsv");
            names.Clear();original=PlayerLoop.GetCurrentPlayerLoop();
            var candidate=original;
            var groups=(PlayerLoopSystem[])original.subSystemList.Clone();
            for(int i=0;i<groups.Length;i++){
                var stage=groups[i];
                if(stage.subSystemList==null||stage.subSystemList.Length==0)continue;
                var entries=new List<PlayerLoopSystem>();
                foreach(var x in stage.subSystemList){
                    var id=names.Count;
                    names.Add(stage.type.Name+"/"+(x.type==null?"unnamed":x.type.Name));
                    entries.Add(Marker(id));entries.Add(x);
                }
                entries.Add(Marker(-1));
                stage.subSystemList=entries.ToArray();groups[i]=stage;
            }
            count=names.Count;elapsed=new long[count];samples=new long[count];maximum=new long[count];
            candidate.subSystemList=groups;
            if(!Same(original,candidate))throw new InvalidOperationException("logical sequence changed");
            PlayerLoop.SetPlayerLoop(candidate);
            inUse=true;prior=-1;
            if(!Same(original,PlayerLoop.GetCurrentPlayerLoop()))throw new InvalidOperationException("Unity sequence mismatch");
        }
        internal static void Arm(){if(inUse)record=true;}
        internal static void End(){
            if(!inUse)return;
            record=false;prior=-1;
            bool intact=Same(original,PlayerLoop.GetCurrentPlayerLoop());
            PlayerLoop.SetPlayerLoop(original);inUse=false;
            using(var f=new StreamWriter(File.Open(path,FileMode.CreateNew))){
                f.WriteLine("stage\tcalls\tticks\tmax\tfrequency\tintact");
                for(int i=0;i<count;i++)f.WriteLine(names[i]+"\t"+samples[i]+"\t"+elapsed[i]+"\t"+maximum[i]+"\t"+Stopwatch.Frequency+"\t"+intact);
            }
        }
    }
}
