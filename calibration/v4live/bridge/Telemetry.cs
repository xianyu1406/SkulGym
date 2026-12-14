using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using HarmonyLib;
using Characters;
using Motion=Characters.Actions.Motion;
using Characters.Projectiles;
using UnityEngine;
using U=UnityEngine.Object;
using A=Characters.Operations.Attack;

namespace SkulGym {
    [Serializable] public class CombatEvent {
        public int id,src,dst,move,shot,unity,dir;
        public string kind,key,tag,clip,shape;
        public float x,y,tx,ty,hp,shield,amount,baseValue;
        public bool crit,canCrit,accepted,hasBox,hasTarget;
        public bool evading,immune,dead;
        public float[] box;
    }
    [Serializable] public class Orb {
        public int id,src,move;
        public string name;
        public float x,y,vx,vy,w,h;
    }
    internal static class Telemetry {
        static Dictionary<int,int> motions=new Dictionary<int,int>();
        static Dictionary<int,int> shots=new Dictionary<int,int>();
        static Dictionary<int,int> parents=new Dictionary<int,int>();
        static Dictionary<object,Character> casters=new Dictionary<object,Character>();
        static List<CombatEvent> events=new List<CombatEvent>();
        static int counter;
        static bool recording;
        static HashSet<int> watched=new HashSet<int>();
        static int epoch;
        static void Watch(Character c){
            int id=Id(c); int turn=epoch;
            if(!watched.Add(id))return;
            c.health.onDie += delegate {
                if(!recording || epoch!=turn)return;
                var ev=New("death",c,"onDie");
                ev.src=id;ev.hp=(float)c.health.currentHealth;ev.dead=true;
            };
        }
        static int Id(Component c){return c==null?0:c.GetInstanceID();}
        public static void Reset(){
            watched.Clear();epoch++;
            recording=false;counter=0;motions.Clear();shots.Clear();parents.Clear();casters.Clear();events.Clear();
        }
        public static void Install(Harmony h) {
            Patch(h,typeof(Motion),"StartBehaviour","Begin",false);
            Patch(h,typeof(Motion),"EndBehaviour","End",false);
            Patch(h,typeof(Projectile),"Fire","Fire",true);
            Patch(h,typeof(Projectile),"Despawn","Gone",false);
            foreach(var t in new[]{typeof(A.InstantAttack),typeof(A.InstantAttack2),typeof(A.SweepAttack),typeof(A.SweepAttack2),typeof(A.CastAttack),typeof(A.PlayerAttack)})
                Patch(h,t,"Run","Cast",false);
            foreach(var ty in new[]{typeof(A.SweepAttack),typeof(A.SweepAttack2)}) {
                var t=AccessTools.Inner(ty,"CollisionDetector");
                foreach(var mi in AccessTools.GetDeclaredMethods(t))if(mi.Name=="Detect")
                    h.Patch(mi,new HarmonyMethod(typeof(Telemetry),"Detect"));
            }
            var damage=typeof(Damage).MakeByRefType();
            var attack=AccessTools.Method(typeof(Character),"Attack",new Type[]{typeof(Character),damage});
            h.Patch(attack,new HarmonyMethod(typeof(Telemetry),"Before"),new HarmonyMethod(typeof(Telemetry),"After"));
            h.Patch(AccessTools.Method(typeof(Character),"Attack",new Type[]{typeof(ITarget),damage}),
                new HarmonyMethod(typeof(Telemetry),"ContactTarget"));
            h.Patch(AccessTools.Method(typeof(Character),"TryAttackCharacter",new Type[]{typeof(ITarget),damage}),
                new HarmonyMethod(typeof(Telemetry),"ContactTry"));
            var take=AccessTools.Method(typeof(Health),"TakeDamage",new Type[]{damage,typeof(double).MakeByRefType()});
            h.Patch(take,new HarmonyMethod(typeof(Telemetry),"HealthBefore"),new HarmonyMethod(typeof(Telemetry),"HealthResult"));
        }
        static void Patch(Harmony h,Type t,string name,string fn,bool after){
            var m=AccessTools.DeclaredMethod(t,name);
            if(m==null)throw new MissingMethodException(t.Name,name);
            var hook=new HarmonyMethod(typeof(Telemetry),fn);
            h.Patch(m,after?null:hook,after?hook:null);
        }
        static CombatEvent New(string kind,Character c,string key) {
            var e=new CombatEvent{kind=kind,src=Id(c),unity=Time.frameCount,id=++counter,key=key};
            if(c!=null){
                var pos=c.transform.position;e.x=pos.x;e.y=pos.y;
                e.dir=c.lookingDirection==Character.LookingDirection.Left?-1:1;
                motions.TryGetValue(e.src,out e.move);
                var m=c.runningMotion;
                if(m!=null && m.action!=null)e.tag=m.action.type.ToString();
                if(m!=null && m.animationInfo!=null && m.animationInfo.defaultClip!=null)e.clip=m.animationInfo.defaultClip.name;
            }
            events.Add(e);
            return e;
        }
        static void Begin(Motion __instance) {
            if(!recording || __instance.owner==null)return;
            var e=New("start",__instance.owner,__instance.name);
            e.tag=__instance.action==null?"":__instance.action.type.ToString();
            e.move=e.id;motions[e.src]=e.id;
            if(__instance.animationInfo!=null && __instance.animationInfo.defaultClip!=null)e.clip=__instance.animationInfo.defaultClip.name;
        }
        static void End(Motion __instance){
            if(!recording || __instance.owner==null)return;
            var e=New("end",__instance.owner,__instance.name);
            if(__instance.action!=null)e.tag=__instance.action.type.ToString();
        }
        static void Fire(Projectile __instance){
            if(!recording)return;
            var e=New("fire",__instance.owner,__instance.name);
            e.shot=e.id;shots[Id(__instance)]=e.id;parents[e.id]=e.move;
        }
        static void Gone(Projectile __instance){
            if(!recording)return;
            var e=New("despawn",__instance.owner,__instance.name);
            shots.TryGetValue(Id(__instance),out e.shot);
            shots.Remove(Id(__instance));
        }
        static void Box(CombatEvent e,Collider2D c){
            if(c==null)return;
            e.shape=c.GetType().Name;
            var b=c.bounds;
            if(b.size.x==0 || b.size.y==0){
                var box=c as BoxCollider2D;
                if(box==null)return;
                Vector3 center=box.transform.TransformPoint(box.offset);
                var v=box.transform.TransformVector(box.size.x,0,0);
                var w=box.transform.TransformVector(0,box.size.y,0);
                b=new Bounds(center,new Vector3(Mathf.Abs(v.x)+Mathf.Abs(w.x),Mathf.Abs(v.y)+Mathf.Abs(w.y),0));
            }
            e.box=new float[]{b.min.x,b.min.y,b.max.x,b.max.y};
            e.hasBox=true;
        }
        static void Cast(object __instance,Character __0){
            if(!recording || __0==null)return;
            var e=New("cast",__0,__instance.GetType().Name);
            var a=__instance as A.InstantAttack;
            if(a!=null)Box(e,a.range);
            var b=__instance as A.InstantAttack2;
            if(b!=null)Box(e,b.range);
            var c=__instance as A.SweepAttack;
            if(c!=null && c.collisionDetector!=null)casters[c.collisionDetector]=__0;
            var d=__instance as A.SweepAttack2;
            if(d!=null){var det=AccessTools.Property(d.GetType(),"collisionDetector").GetValue(d,null);if(det!=null)casters[det]=__0;Box(e,d.range);}
        }
        static void Detect(object __instance){
            Character c;
            if(!recording || !casters.TryGetValue(__instance,out c))return;
            var e=New("sweep",c,"Detect");
            Box(e,AccessTools.Field(__instance.GetType(),"_collider").GetValue(__instance) as Collider2D);
        }
        static CombatEvent DamageEvent(string kind,Character from,Character to,Damage damage){
            var e=New(kind,from,damage.attackType.ToString());
            e.tag=damage.motionType.ToString();
            e.crit=damage.critical;e.canCrit=damage.canCritical;e.baseValue=(float)damage.@base;
            var shot=damage.attacker.projectile as Projectile;
            if(shot!=null)shots.TryGetValue(Id(shot),out e.shot);
            if(e.shot!=0 && parents.ContainsKey(e.shot))e.move=parents[e.shot];
            if(to!=null){
                e.hasTarget=true;e.dst=Id(to);e.tx=to.transform.position.x;e.ty=to.transform.position.y;
                e.hp=(float)to.health.currentHealth;
                e.evading=to.evasion!=null && to.evasion.value;
                e.immune=to.invulnerable!=null && to.invulnerable.value;
                e.dead=to.health.dead;
                if(to.health.shield!=null)e.shield=(float)to.health.shield.amount;
                Box(e,to.collider);
            }
            return e;
        }
        static void ContactTarget(Character __instance,ITarget __0,ref Damage __1){
            if(recording && __0!=null)DamageEvent("target",__instance,__0.character,__1);
        }
        static void ContactTry(Character __instance,ITarget __0,ref Damage __1){
            if(recording && __0!=null)DamageEvent("try",__instance,__0.character,__1);
        }
        static void HealthBefore(Health __instance,ref Damage __0){
            if(recording)DamageEvent("prehp",__0.attacker.character,__instance.owner,__0);
        }
        static void Before(Character __instance,Character __0,ref Damage __1){
            if(recording)DamageEvent("attempt",__instance,__0,__1);
        }
        static void After(Character __instance,Character __0,ref Damage __1){
            if(recording)DamageEvent("after",__instance,__0,__1);
        }
        static void HealthResult(Health __instance,ref Damage __0,ref double __1,bool __result){
            if(!recording)return;
            var e=DamageEvent("health",__0.attacker.character,__instance.owner,__0);
            e.amount=(float)__1;e.accepted=__result;
        }
        public static void Sample(State s,Character p,Character[] foes) {
            Watch(p);
            foreach(var ch in foes) Watch(ch);
            s.playerId=Id(p);s.actorDt=p.chronometer.master.deltaTime;
            s.enemyIds=foes.Take(24).Select(x=>Id(x)).ToArray();
            s.enemyBoxes=foes.Take(24).SelectMany(x=>{
                if(x.collider==null)return new float[4];
                var b=x.collider.bounds;return new float[]{b.min.x,b.min.y,b.max.x,b.max.y};
            }).ToArray();
            s.enemyAction=foes.Take(24).Select(x=>x.runningMotion==null || x.runningMotion.action==null?"":x.runningMotion.action.type.ToString()).ToArray();
            s.enemyShields=foes.Take(24).Select(x=>x.health.shield==null?0f:(float)x.health.shield.amount).ToArray();
            motions.TryGetValue(s.playerId,out s.moveId);
            s.orbs=U.FindObjectsOfType<Projectile>().Where(x=>x!=null && x.isActiveAndEnabled).Select(x=>{
                int id=0;int key=Id(x);
                if(!shots.TryGetValue(key,out id)){id=++counter;shots[key]=id;}
                var size=x.collider==null?Vector3.zero:x.collider.bounds.size;
                int m;parents.TryGetValue(id,out m);
                return new Orb{id=id,src=Id(x.owner),name=x.name,x=x.transform.position.x,y=x.transform.position.y,
                    vx=x.direction.x*x.speed,vy=x.direction.y*x.speed,w=size.x,h=size.y,move=m};
            }).ToArray();
            s.events=events.ToArray();events.Clear();recording=true;
        }
    }
}


