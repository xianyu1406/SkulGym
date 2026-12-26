// Native campaigns only. The scene walker and exact candidate-order check
// have the same body as the separately measured local actor experiment.
using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.SceneManagement;
using U=UnityEngine.Object;

namespace SkulGym {
    internal static partial class QueryAudit {
        static readonly string mode=Environment.GetEnvironmentVariable("PILOT_SCENE_READ")??"off";
        static int tick=-1,room;
        static bool busy;
        static readonly List<GameObject> roots=new List<GameObject>();
        static readonly List<int> handles=new List<int>();
        static readonly Dictionary<Type,Action<GameObject>> getters=new Dictionary<Type,Action<GameObject>>();
        static class Fetch<T> where T:Component{
            static readonly List<T> scratch=new List<T>();
            public static void Into(GameObject root){
                scratch.Clear();
                try{
                    root.GetComponentsInChildren<T>(false,scratch);
                    foreach(var c in scratch){
                        if(c==null||!c.gameObject.activeInHierarchy)continue;
                        if((c.hideFlags&HideFlags.DontSave)==HideFlags.DontSave)continue;
                        all.Add(c);
                    }
                }finally{scratch.Clear();}
            }
        }
        static readonly List<Component> all=new List<Component>();
        static void Clear(){roots.Clear();handles.Clear();all.Clear();}
        static int rootCount;
        static void Traverse(Scene scene,Type kind){
            if(handles.Contains(scene.handle))return;
            if(!scene.IsValid()||!scene.isLoaded)throw new InvalidOperationException("unloaded");
            handles.Add(scene.handle);
            if(roots.Capacity<=scene.rootCount)roots.Capacity=scene.rootCount+4;
            scene.GetRootGameObjects(roots);
            rootCount+=roots.Count;
            Action<GameObject> fetch;
            if(!getters.TryGetValue(kind,out fetch)){
                var m=typeof(Fetch<>).MakeGenericType(kind).GetMethod("Into");
                fetch=(Action<GameObject>)Delegate.CreateDelegate(typeof(Action<GameObject>),m);
                getters.Add(kind,fetch);
            }
            foreach(var root in roots){
                if(!root || !root.activeInHierarchy)continue;
                // Include components directly on a root. Do not activate disabled objects.
                fetch(root);
            }
        }
        static readonly Comparison<Component> order=(a,b)=>a.GetInstanceID().CompareTo(b.GetInstanceID());
        internal static void Begin(int t,int r){
            if(mode=="off")return;
            if(!enabled){
                string path=Environment.GetEnvironmentVariable("PILOT_LOG");
                if((mode!="dual"&&mode!="guarded")||!NativeSlot.Enabled||
                   !Application.isBatchMode||SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Null||
                   String.IsNullOrEmpty(path)||!Path.IsPathRooted(path)||!Directory.Exists(path))
                    throw new InvalidOperationException("Scene reader requires a supervised private native campaign");
                OpenPolicy(path,0);
            }
            tick=t;room=r;
        }
        internal static void Close(){WritePolicy();tick=-1;}
        internal static T[] Of<T>(string source)where T:U {
            if(enabled)return Search<T>(typeof(T),source,false);
            return U.FindObjectsOfType<T>();
        }
        internal static U[] Of(Type kind,string source){
            if(enabled)return Search<U>(kind,source,true);
            return U.FindObjectsOfType(kind);
        }
    }
}
