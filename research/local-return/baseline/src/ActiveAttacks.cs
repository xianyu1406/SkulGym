using System;
using System.Collections.Generic;
using Characters;
using Characters.Operations;
using HarmonyLib;
using UnityEngine;
using Attack=Characters.Operations.Attack;

namespace SkulGym {
    public sealed partial class State { public int secondaryCues; public string[] warningLabels; }
    // Independently animated attacks such as spikes can remain on-screen while their owner is idle.
    // Track only spawned attacks that have shown a visible sprite. They share the regular dodge model.
    internal static class ActiveAttacks {
        sealed class Running {
            public OperationInfos source;
            public Character owner;
            public SpriteRenderer[] indicators;
            public float age,speed,end;
            public int tick; public bool visible;
            public List<Warning> windows=new List<Warning>();
        }
        struct Warning {
            public float delay;
            public Collider2D hit;
            public string kind;
        }
        static readonly List<Running> active=new List<Running>();
        static readonly System.Reflection.FieldInfo ops=AccessTools.Field(typeof(OperationInfos),"_operations");
        static readonly System.Reflection.PropertyInfo list=AccessTools.Property(ops.FieldType,"components");
        static readonly Type info=list.PropertyType.GetElementType();
        static readonly System.Reflection.PropertyInfo delay=AccessTools.Property(info,"timeToTrigger");
        static readonly System.Reflection.PropertyInfo operation=AccessTools.Property(info,"operation");
        public static void Install(Harmony h){
            var src=AccessTools.Method(typeof(OperationInfos),"Run",new[]{typeof(Character),typeof(float)});
            h.Patch(src,null,new HarmonyMethod(typeof(ActiveAttacks),"Started"));
        }
        public static void Reset(){active.Clear();}
        static void Started(OperationInfos __instance,Character __0,float __1){
            if(__instance==null||__0==null||__1<=0||__0.type==Character.Type.Player||__0.type==Character.Type.PlayerMinion||!__instance.running)return;
            var component=ops.GetValue(__instance);
            var arr=component==null?null:list.GetValue(component,null) as Array;
            if(arr==null)return;
            Running state=null;
            foreach(var row in arr){
                if(row==null)continue;
                float at=(float)delay.GetValue(row,null);if(at<.04f)continue;
                var op=operation.GetValue(row,null) as Component;if(!op)continue;
                Collider2D hit=null;
                var i=op as Attack.InstantAttack;if(i!=null)hit=i.range;
                var i2=op as Attack.InstantAttack2;if(i2!=null)hit=i2.range;
                var sweep=op as Attack.SweepAttack;if(sweep!=null)hit=ContactLog.Hitbox(sweep);
                var sweep2=op as Attack.SweepAttack2;if(sweep2!=null)hit=sweep2.range;
                if(!hit)continue;
                if(state==null){
                    var runner=__instance.GetComponentInParent<OperationRunner>();
                    var markers=runner ? runner.GetComponentsInChildren<SpriteRenderer>(true):__instance.GetComponentsInChildren<SpriteRenderer>(true);
                    if(markers.Length==0||markers.Length>100)return;
                    state=new Running{source=__instance,owner=__0,speed=__1,tick=Time.frameCount,indicators=markers};
                    for(int n=active.Count-1;n>=0;n--)if(active[n].source==__instance)active.RemoveAt(n);
                    active.Add(state);
                }
                state.windows.Add(new Warning{delay=at,hit=hit,kind=op.GetType().Name});
                state.end=Math.Max(state.end,at);
            }
        }
        public static void Observe(State s,Character[] foes,List<float> cues,List<string> kinds,List<float> axes){
            int frame=Time.frameCount;
            List<string> labels=null;
            for(int n=active.Count-1;n>=0;n--){
                Running a=active[n];
                if(!a.source||!a.owner||!a.source.running||!a.source.isActiveAndEnabled || frame-a.tick>16 || a.age>a.end+.05f){
                    active.RemoveAt(n);continue;
                }
                float delta=a.speed*Chronometer.global.deltaTime;
                a.age+=Math.Max(0,frame-a.tick)*delta;a.tick=frame;
                if(delta<=0)continue;
                if(!a.visible){
                    foreach(var mark in a.indicators){
                        if(mark && mark.enabled && mark.sprite && mark.color.a>.04f && mark.gameObject.activeInHierarchy){a.visible=true;break;}
                    }
                }
                if(!a.visible)continue;
                int i=Array.IndexOf(foes,a.owner);if(i<0)continue;
                foreach(Warning w in a.windows){
                    float ticks=(w.delay-a.age)/delta;
                    if(!w.hit||ticks< -1 || ticks>30)continue;
                    Bounds b=w.hit.bounds;
                    if(b.size.x<.02f){
                        var box=w.hit as BoxCollider2D;var circle=w.hit as CircleCollider2D;
                        Vector2 size=box!=null?box.size:circle!=null?Vector2.one*2*circle.radius:Vector2.zero;
                        Vector2 dx=w.hit.transform.TransformVector(size.x,0,0),dy=w.hit.transform.TransformVector(0,size.y,0);
                        b=new Bounds(w.hit.transform.TransformPoint(w.hit.offset),new Vector3(Math.Abs(dx.x)+Math.Abs(dy.x),Math.Abs(dx.y)+Math.Abs(dy.y),0));
                    }
                    if(b.size.x<.02f||b.size.y<.02f)continue;
                    kinds.Add(w.kind);Footprint.Note(axes,w.hit);cues.AddRange(new[]{(float)i,ticks,b.min.x,b.min.y,b.max.x,b.max.y});
                    if(labels==null)labels=new List<string>();
                    labels.Add(a.source.name+"/"+w.hit.name);s.secondaryCues++;
                }
            }
            if(labels!=null)s.warningLabels=labels.ToArray();
        }
    }
}
