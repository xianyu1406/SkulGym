using System;
using System.Collections.Generic;
using HarmonyLib;
using Characters;
using Characters.Projectiles;
using U=UnityEngine.Object;

namespace SkulGym {
    // Observe newly spawned objects immediately; periodically refresh to include pooled components.
    internal static class LiveObjects {
        static readonly HashSet<Projectile> flying=new HashSet<Projectile>();
        static readonly HashSet<Character> actors=new HashSet<Character>();
        static readonly HashSet<InteractiveObject> props=new HashSet<InteractiveObject>();
        static int generation=-1;
        internal static void Install(Harmony h){
            Watch(h,typeof(Projectile),"Fire","Fired",true);
            Watch(h,typeof(Projectile),"Despawn","Gone",false);
            Watch(h,typeof(Character),"Awake","Spawn",true);
            Watch(h,typeof(Character),"OnDestroy","Retire",false);
            Watch(h,typeof(InteractiveObject),"Awake","Object",true);
        }
        static void Watch(Harmony h,Type kind,string name,string method,bool after){
            var observe=new HarmonyMethod(typeof(LiveObjects),method);
            h.Patch(AccessTools.DeclaredMethod(kind,name),after?null:observe,after?observe:null);
        }
        static void Fired(Projectile __instance){flying.Add(__instance);}
        static void Gone(Projectile __instance){flying.Remove(__instance);}
        static void Spawn(Character __instance){actors.Add(__instance);}
        static void Retire(Character __instance){actors.Remove(__instance);}
        static void Object(InteractiveObject __instance){props.Add(__instance);}
        internal static HashSet<Character> Actors{get{return actors;}}
        internal static HashSet<InteractiveObject> Props{get{return props;}}
        internal static HashSet<Projectile> Bullets{get{return flying;}}
        internal static void Refresh(int frame,int room){
            bool all=frame==0||room!=generation;generation=room;
            if(all||frame%32==0){
                actors.Clear();actors.UnionWith(QueryAudit.Of<Character>("LiveObjects"));
            }
            if(all||frame%23==0){
                props.Clear();props.UnionWith(QueryAudit.Of<InteractiveObject>("LiveObjects"));
            }
            if(all||frame%40==0){
                flying.Clear();flying.UnionWith(QueryAudit.Of<Projectile>("LiveObjects"));
            }
        }
    }
}
