using System;
using System.Collections.Generic;
using UnityEngine;
using Characters;
using HarmonyLib;
using Level;
using U=UnityEngine.Object;
namespace SkulGym {
    public sealed partial class State {public float[] wardBoxes;public int[] wardIds;}
    // Read the in-world connections that protect enemies. If an attack is being
    // absorbed by a destructible anchor, route to the anchor instead of repeating it.
    internal static class Protection {
        static readonly Type cls=AccessTools.TypeByName("Level.Objects.DivineShield");
        static readonly System.Reflection.FieldInfo prop=AccessTools.Field(cls,"_prop");
        static readonly System.Reflection.FieldInfo target=AccessTools.Field(cls,"_target");
        static readonly System.Reflection.FieldInfo loop=AccessTools.Field(cls,"_spawnedLoopEffect");
        static U[] active;
        static int room=-1,last=-200;
        static readonly System.Reflection.FieldInfo linked=AccessTools.Field(typeof(Prop),"_targets");
        static Bounds Shape(Prop obj){
            var b=obj.collider.bounds;
            if(b.size.x>.04f&&b.size.y>.04f)return b;
            var parts=linked.GetValue(obj) as Characters.Target[];
            if(parts!=null)foreach(var a in parts){
                if(!a||!a.isActiveAndEnabled||!a.collider||!a.collider.enabled)continue;
                b=a.collider.bounds;if(b.size.x>.04f&&b.size.y>.04f)return b;
            }
            return new Bounds(obj.transform.position+Vector3.up*.64f,new Vector3(.84f,1.28f,0));
        }
        public static void Read(State s,Character[] foes){
            if(foes.Length==0)return;
            if(room!=s.room||s.frame-last>53||s.frame<=last&&s.frame==0 || s.frame<last||active==null){
                active=QueryAudit.Of(cls,"Protection");room=s.room;last=s.frame;
            }
            foreach(var anchor in active){
                if(!anchor)continue;
                var who=target.GetValue(anchor) as Character;
                if(!who)continue;
                int j=Array.IndexOf(foes,who);if(j<0)continue;
                var obj=prop.GetValue(anchor) as Prop;
                if(!obj||obj.destroyed||!obj.isActiveAndEnabled||!obj.collider || !obj.collider.enabled || !obj.collider.gameObject.activeInHierarchy)continue;
                var effect=loop.GetValue(anchor) as Component;
                if(!effect||!effect.gameObject.activeInHierarchy)continue;
                var b=Shape(obj);
                if(s.wardIds!=null&&s.wardIds[j]!=0){
                    float oldX=.5f*(s.wardBoxes[4*j]+s.wardBoxes[4*j+2]);
                    float oldCost=Math.Abs(oldX-s.footX)+1.45f*Math.Abs(s.wardBoxes[4*j+1]-s.footY);
                    float cost=Math.Abs(b.center.x-s.footX)+1.45f*Math.Abs(b.min.y-s.footY);
                    if(cost>=oldCost)continue;
                }
                if(s.wardBoxes==null){s.wardBoxes=new float[foes.Length*4];s.wardIds=new int[foes.Length];}
                int k=4*j;s.wardIds[j]=obj.GetInstanceID();s.wardBoxes[k]=b.min.x;s.wardBoxes[k+1]=b.min.y;
                s.wardBoxes[k+2]=b.max.x;s.wardBoxes[k+3]=b.max.y;
            }
        }
    }
    internal static partial class Pilot {
        static bool Guarded(State s,int i){return s.wardIds!=null && s.wardIds[i]!=0;}
        static float WardX(State s,int i){return (s.wardBoxes[4*i]+s.wardBoxes[4*i+2])*.5f;}
        static float WardY(State s,int i){return s.wardBoxes[4*i+1];}
        static int RemoveWard(State s,int i,float dx,float dy,float w,float h){
            int door=ClearPassage(s,s.footX+dx);if(door>=0)return door;
            int dir=Dir(dx,.05f);
            if(Math.Abs(dx)<w+1.03f && dy<s.bodyHeight+.34f && dy+h>-.46f){
                Why="break protection";
                if(dir!=0 && dir!=(s.facing>0?R:L))return dir;
                return Pulse(Attack,5);
            }
            int key=nav.Go(s,s.footX+dx,s.footY+dy);
            Why="reach protection "+nav.note;
            return key;
        }
    }
}
