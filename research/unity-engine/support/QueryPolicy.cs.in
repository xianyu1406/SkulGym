// Opt-in Unity query experiments. Static scratch storage belongs to this
// controller only. The original query, its full output order and callbacks
// are retained on every comparison tick and as fallback for the whole run.
using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.SceneManagement;
using U=UnityEngine.Object;
namespace SkulGym {
    internal static partial class QueryAudit {
        sealed class Visit {
            public int age=0, nativeChecks=0, returned=0, candidates=0;
        }
        static readonly Dictionary<Type,Visit> visits=new Dictionary<Type,Visit>();
        static bool enabled,disabled;
        static string outcome,coverage;
        static int sampled,used,faults,after,firstFault,roomFlag,sceneFlag,totalScenes;
        static string reason;
        static void OpenPolicy(string folder,int index){
            enabled=true;disabled=false;
            visits.Clear();Clear();sampled=used=faults=after=0;
            firstFault=roomFlag=sceneFlag=totalScenes=-1;reason="";
            outcome=Path.Combine(folder,"query-outcome-"+index.ToString("D3")+".tsv");
            coverage=Path.Combine(folder,"query-usage-"+index.ToString("D3")+".tsv");
        }
        static void WritePolicy(){
            if(!enabled)return;
            enabled=false;
            using(var f=new StreamWriter(File.Open(outcome,FileMode.CreateNew))){
                f.WriteLine("mode\tsampled\tused\tfaults\tnativeAfter\tfirstFault\tsource");
                f.WriteLine(mode+"\t"+sampled+"\t"+used+"\t"+faults+"\t"+after+"\t"+firstFault+"\t"+reason);
            }
            using(var f=new StreamWriter(File.Open(coverage,FileMode.CreateNew))){
                f.WriteLine("kind\tattempts\tchecked\tused");
                foreach(var p in visits){
                    var v=p.Value;
                    f.WriteLine(p.Key.FullName+"\t"+v.candidates+"\t"+v.nativeChecks+"\t"+v.returned);
                }
            }
            visits.Clear();Clear();
        }
        static void Disable(Type kind,string site,string cause){
            disabled=true;faults++;
            if(firstFault<0){firstFault=tick;reason=site+"."+kind.FullName+":"+cause;}
        }
        static T[] Original<T>(Type kind,bool dynamicType)where T:U {
            if(dynamicType)return (T[])(object)U.FindObjectsOfType(kind);
            return U.FindObjectsOfType<T>();
        }
        static T[] Search<T>(Type kind,string caller,bool dynamicType)where T:U {
            if(tick<0||busy||disabled){
                if(disabled)after++;
                return Original<T>(kind,dynamicType);
            }
            int scenes=SceneManager.sceneCount;
            int scene=SceneManager.GetActiveScene().handle;
            if(roomFlag!=room ||sceneFlag!=scene||totalScenes!=scenes){
                foreach(var node in visits.Values)node.age=0;
                roomFlag=room;sceneFlag=scene;totalScenes=scenes;
            }
            Visit visit;
            if(!visits.TryGetValue(kind,out visit))visits.Add(kind,visit=new Visit());
            bool compare=mode=="dual"||visit.age<2||visit.age%16==0;
            visit.age++;visit.candidates++;
            T[] candidate=null;
            busy=true;rootCount=0;
            try{
                if(!typeof(Component).IsAssignableFrom(kind))throw new InvalidOperationException("kind");
                for(int i=0;i<scenes;i++)Traverse(SceneManager.GetSceneAt(i),kind);
                Traverse(Bridge.HostScene,kind);
                if(roots==null||rootCount==0||scenes!=SceneManager.sceneCount)throw new InvalidOperationException("transition");
                all.Sort(order);
                candidate=new T[all.Count];
                for(int i=0;i<all.Count;i++)candidate[i]=(T)(U)all[i];
            }catch(Exception ex){Disable(kind,caller,ex.GetType().Name);}
            finally{Clear();busy=false;}
            if(disabled)return Original<T>(kind,dynamicType);
            if(compare){
                T[] actual=Original<T>(kind,dynamicType);
                sampled++;visit.nativeChecks++;
                if(actual.Length!=candidate.Length)Disable(kind,caller,"count");
                else for(int i=0;i<actual.Length;i++)if((U)actual[i]!=(U)candidate[i]){
                    Disable(kind,caller,"identity_or_order");break;
                }
                return actual;
            }
            used++;visit.returned++;
            return candidate;
        }
    }
}
