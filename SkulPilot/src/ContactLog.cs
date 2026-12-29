using System;
using HarmonyLib;
using Characters;
using Characters.Projectiles;
using A=Characters.Operations.Attack;
using System.Collections.Generic;
using UnityEngine;

namespace SkulGym {
    public sealed partial class State {
        public string[] hits;
        public string[] deaths;
        public float[] sweeps;
        public string[] sweepNames;
        public int[] projectileIds;
        public string[] projectileKinds;
        public string[] attackSources;
    }
    // Observe running attacks and issued damage after it happens. Hooks never return a replacement value.
    internal static class ContactLog {
        static readonly List<string> hurts=new List<string>(),deaths=new List<string>();
        static readonly Dictionary<object,Character> casters=new Dictionary<object,Character>();
        static readonly HashSet<int> known=new HashSet<int>();
        static readonly List<float> sweeps=new List<float>(),axes=new List<float>();
        static readonly List<string> names=new List<string>();
        static readonly System.Reflection.FieldInfo collision=AccessTools.Field(AccessTools.Inner(typeof(A.SweepAttack),"CollisionDetector"),"_collider");
        static int oldRoom;
        internal static void Install(Harmony h){
            var take=AccessTools.Method(typeof(Health),"TakeDamage",new[]{typeof(Damage).MakeByRefType(),typeof(double).MakeByRefType()});
            h.Patch(take,null,new HarmonyMethod(typeof(ContactLog),"Result"));
            foreach(var ty in new[]{typeof(A.SweepAttack),typeof(A.SweepAttack2)}){
                h.Patch(AccessTools.DeclaredMethod(ty,"Run"),new HarmonyMethod(typeof(ContactLog),"Begin"));
                var t=AccessTools.Inner(ty,"CollisionDetector");
                foreach(var mi in AccessTools.GetDeclaredMethods(t))if(mi.Name=="Detect")
                    h.Patch(mi,new HarmonyMethod(typeof(ContactLog),"Scan"));
            }
        }
        internal static Collider2D Hitbox(A.SweepAttack a){
            return a.collisionDetector==null?null:collision.GetValue(a.collisionDetector) as Collider2D;
        }
        static void Begin(object __instance,Character __0){
            if(__0==null||__0.type==Character.Type.Player||__0.type==Character.Type.PlayerMinion)return;
            var det=AccessTools.Property(__instance.GetType(),"collisionDetector").GetValue(__instance,null);
            if(det!=null)casters[det]=__0;
        }
        static void Scan(object __instance){
            Character c;
            if(!casters.TryGetValue(__instance,out c)||c==null||names.Count>=128)return;
            var field=AccessTools.Field(__instance.GetType(),"_collider");
            var hit=field==null?null:field.GetValue(__instance) as Collider2D;
            if(hit==null)return;
            var b=hit.bounds;
            if(b.size.x<.001f){
                var box=hit as BoxCollider2D;var circ=hit as CircleCollider2D;
                Vector2 size=box!=null?box.size:(circ!=null?Vector2.one*circ.radius*2f:Vector2.zero);
                Vector3 dx=hit.transform.TransformVector(size.x,0,0),dy=hit.transform.TransformVector(0,size.y,0);
                b=new Bounds(hit.transform.TransformPoint(hit.offset),new Vector3(Math.Abs(dx.x)+Math.Abs(dy.x),Math.Abs(dx.y)+Math.Abs(dy.y),0));
            }
            if(b.size.x<.01f)return;
            names.Add(c.key+"|"+hit.name);Footprint.Note(axes,hit);
            sweeps.AddRange(new[]{b.min.x,b.min.y,b.max.x,b.max.y,(float)c.GetInstanceID()});
        }
        static void Result(Health __instance,ref Damage __0,ref double __1,bool __result){
            if(__instance.owner==null)return;
            if(__instance.owner.type!=Character.Type.Player){Performance.Hit(__instance.owner,__0,__1,__result);return;}
            if(hurts.Count>=24)return;
            Character a=__0.attacker.character;
            var shot=__0.attacker.projectile as Projectile;
            if(ThreatTrace.Active)ThreatTrace.Received(a==null?0:a.GetInstanceID(),shot==null?0:shot.GetInstanceID(),__1,__result);
            if(GroundSurvey.Active&&ThreatTrace.Active)
                GroundSurvey.Credit(__0,ThreatTrace.PreviousTick,ThreatTrace.Reading,__instance.owner.GetInstanceID(),true,__result,__1,0);
            string name=a==null?"other":a.key.ToString();
            string act=a!=null&&a.runningMotion!=null?a.runningMotion.name:"";
            string id=a==null?"":a.GetInstanceID().ToString();
            hurts.Add(name+"|"+id+"|"+act+"|"+(shot==null?"":shot.name)+"|"+__0.motionType+"|"+__1.ToString("F2",System.Globalization.CultureInfo.InvariantCulture)+"|"+__result);
        }
        static int oldFrame=-1;
        internal static void Observe(State s,Character[] foes,Projectile[] shots,bool consume){
            bool reset=s.frame==0&&oldFrame!=0;
            oldFrame=s.frame;
            if(oldRoom!=s.room||reset){known.Clear();casters.Clear();oldRoom=s.room;}
            foreach(var c in foes){
                if(c.type!=Character.Type.Boss && c.type!=Character.Type.Adventurer && c.type!=Character.Type.Named)continue;
                var id=c.GetInstanceID();
                if(!known.Add(id))continue;
                string label=c.type+"|"+c.key+"|"+id;
                c.health.onDie+=delegate {deaths.Add(label);};
            }
            if(deaths.Count>0){s.deaths=deaths.ToArray();if(consume)deaths.Clear();}
            if(hurts.Count>0){s.hits=hurts.ToArray();if(consume)hurts.Clear();}
            if(names.Count>0){s.sweeps=sweeps.ToArray();s.sweepNames=names.ToArray();s.sweepAxes=axes.ToArray();if(consume){sweeps.Clear();names.Clear();axes.Clear();}}
            if(shots.Length>0){
                s.projectileIds=Array.ConvertAll(shots,x=>x.GetInstanceID());
                s.projectileKinds=Array.ConvertAll(shots,x=>x.name);
            }
        }
    }
}
