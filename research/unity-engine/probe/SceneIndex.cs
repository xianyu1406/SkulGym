// Development observer: a candidate list is compared against the unchanged
// native selection, including its return order. All failures are retained.
using System;
using System.Collections.Generic;
using System.IO;
using Stopwatch=System.Diagnostics.Stopwatch;
using UnityEngine;
using U=UnityEngine.Object;
namespace SkulGym {
    internal static class SceneIndex {
        internal static readonly string mode=Environment.GetEnvironmentVariable("LAB_INDEX")??"off";
        internal static readonly bool shadow=mode=="audit";
        internal static readonly bool on=mode!="off";
        internal static bool Select(string kind){return shadow||Array.IndexOf(mode.Split(','),kind)>=0;}
        static StreamWriter proof;
        internal static void Open(string folder,int index){
            if(!on)return;
            proof=new StreamWriter(File.Open(Path.Combine(folder,"index-"+index.ToString("D3")+".tsv"),FileMode.CreateNew));
            proof.WriteLine("frame\troom\tkind\toracle\tcandidate\tsame\tmissing\textra\torder\toriginal_ticks\tcandidate_ticks\tpool\treset");
        }
        internal static void Log(int t,int room,string kind,int orig,int count,bool same,int miss,int extra,int order,long refCost,long altCost,int kept,bool reset){
            if(proof==null)return;
            proof.WriteLine(t+"\t"+room+"\t"+kind+"\t"+orig+"\t"+count+"\t"+(same?1:0)+"\t"+miss+"\t"+extra+"\t"+order+"\t"+refCost+"\t"+altCost+"\t"+kept+"\t"+(reset?1:0));
        }
        internal static void Close(){if(proof!=null){proof.Dispose();proof=null;}}
    }
    internal sealed class IndexList<T> where T:Component {
        readonly string label;
        readonly bool enabled;
        readonly HashSet<T> seen=new HashSet<T>();
        readonly List<T> live=new List<T>();
        readonly List<T> dead=new List<T>();
        static readonly Comparison<T> compare=(a,b)=>a.GetInstanceID().CompareTo(b.GetInstanceID());
        public IndexList(string code){label=code;enabled=SceneIndex.on&&SceneIndex.Select(code);}
        public void Born(T t){if(enabled&&t!=null)seen.Add(t);}
        public void Clear(){if(enabled){seen.Clear();live.Clear();dead.Clear();}}
        public void Retire(T t){if(enabled)seen.Remove(t);}
        public void Load(int tick,int room,bool all,HashSet<T> target){
            if(!enabled){target.Clear();target.UnionWith(U.FindObjectsOfType<T>());return;}
            long begin=Stopwatch.GetTimestamp();T[] oracle=null;
            bool check=SceneIndex.shadow||all;
            if(check)oracle=U.FindObjectsOfType<T>();
            long start=Stopwatch.GetTimestamp();
            if(all){
                Clear();seen.UnionWith(oracle);
                target.Clear();target.UnionWith(oracle);
                SceneIndex.Log(tick,room,label,oracle.Length,oracle.Length,true,0,0,0,start-begin,Stopwatch.GetTimestamp()-start,seen.Count,true);
                return;
            }
            live.Clear();dead.Clear();
            foreach(var obj in seen){
                if(obj==null)dead.Add(obj);
                else if(obj.gameObject.activeInHierarchy)live.Add(obj);
            }
            foreach(var q in dead)seen.Remove(q);
            live.Sort(compare);
            long elapsed=Stopwatch.GetTimestamp()-start;
            int miss=0,extra=0,diff=0;
            if(check) {
                if(live.Count!=oracle.Length)diff++;
                for(int i=0;i<oracle.Length;i++){
                    if(!live.Contains(oracle[i]))miss++;
                    if(i<live.Count&&live[i]!=oracle[i])diff++;
                }
                foreach(var v in live)if(Array.IndexOf(oracle,v)<0)extra++;
            }
            SceneIndex.Log(tick,room,label,check?oracle.Length:-1,live.Count,check&&diff==0&&miss==0&&extra==0,miss,extra,diff,start-begin,elapsed,seen.Count,false);
            target.Clear();
            if(check)target.UnionWith(oracle);
            else target.UnionWith(live);
        }
    }
}
