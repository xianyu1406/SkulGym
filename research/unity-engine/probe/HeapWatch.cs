using System;
using System.IO;
using UnityEngine;
using UnityEngine.Profiling;
using Stopwatch=System.Diagnostics.Stopwatch;
namespace SkulGym{
    // Diagnostic runs only; never release assets from this observer.
    internal static class HeapWatch {
        static readonly bool wanted=Environment.GetEnvironmentVariable("LAB_MEMORY")=="1";
        static readonly bool breakdown=Environment.GetEnvironmentVariable("LAB_ASSETS")=="1";
        static StreamWriter f,g;static int map=-1,change;
        static readonly Type[] kinds={typeof(Texture2D),typeof(RenderTexture),typeof(Sprite),typeof(AudioClip),typeof(AnimationClip),typeof(Material),typeof(Mesh),
                                     typeof(TextAsset),typeof(GameObject),typeof(MonoBehaviour),typeof(ParticleSystem),typeof(Collider2D)};
        internal static void Start(string folder,int i){
            if(!wanted)return;
            map=-1;change=0;
            f=new StreamWriter(File.Open(Path.Combine(folder,"heap-"+i.ToString("D3")+".tsv"),FileMode.CreateNew));
            f.WriteLine("tick\troom\tallocated\treserved\tunused\tmonoUsed\tmonoHeap\tgc\tgraphics\tmanaged");
            if(breakdown){
                g=new StreamWriter(File.Open(Path.Combine(folder,"assets-"+i.ToString("D3")+".tsv"),FileMode.CreateNew));
                g.WriteLine("tick\troom\ttype\tobjects\tbytes\tscanTicks\tfrequency");
            }
        }
        internal static void Stop(){
            if(f!=null){f.Dispose();f=null;}if(g!=null){g.Dispose();g=null;}
        }
        internal static void Check(int t,int room){
            if(f==null)return;
            bool fresh=room!=map;if(fresh){map=room;change=t;}
            if(fresh||t%120==0)f.WriteLine(t+"\t"+room+"\t"+Profiler.GetTotalAllocatedMemoryLong()+"\t"+Profiler.GetTotalReservedMemoryLong()+"\t"+Profiler.GetTotalUnusedReservedMemoryLong()+"\t"+Profiler.GetMonoUsedSizeLong()+"\t"+Profiler.GetMonoHeapSizeLong()+"\t"+GC.CollectionCount(0)+"\t"+Profiler.GetAllocatedMemoryForGraphicsDriver()+"\t"+GC.GetTotalMemory(false));
            if(g==null||(!fresh&&t%28800!=0&&t!=change+240))return;
            foreach(Type k in kinds){
                long then=Stopwatch.GetTimestamp();
                var all=Resources.FindObjectsOfTypeAll(k);
                long sum=0;
                foreach(var a in all)if(a!=null)sum+=Profiler.GetRuntimeMemorySizeLong(a);
                long cost=Stopwatch.GetTimestamp()-then;
                g.WriteLine(t+"\t"+room+"\t"+k.Name+"\t"+all.Length+"\t"+sum+"\t"+cost+"\t"+Stopwatch.Frequency);
            }
        }
    }
}
