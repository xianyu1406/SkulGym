// Extra read-only channels for the current level. All interaction goes through the input map.
using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using Level;
using Characters;
using Characters.Gear.Items;
using Characters.Operations;
using Characters.Projectiles;
using Data;
using HarmonyLib;
using UnityEngine.EventSystems;
using U=UnityEngine.Object;
using A=Characters.Operations.Attack;
using M=Characters.Actions.Motion;

namespace SkulGym {
    public sealed partial class State {
        public bool[] canSalvage; public string[] slots, stock, labels, focusOptions, triggerKinds, tiles, mapKinds;
        public int[] prices, objectIds;
        public float[] segments, triggers, enemyTiming, springs,launchers; public float recoverable,gray; public int menuIndex=-1;public float[] spikes;public string[] hazards;
        public string dialogueName, focusName, resultSource, sensorError;
        public bool normalFlag;
    }
    internal static class Field {
        static readonly System.Reflection.FieldInfo sequence=AccessTools.Field(typeof(M),"_operationInfos");
        static readonly System.Reflection.PropertyInfo Op=AccessTools.Property(sequence.FieldType.GetElementType(),"operation");
        static readonly System.Reflection.PropertyInfo Trigger=AccessTools.Property(sequence.FieldType.GetElementType(),"timeToTrigger");
        static readonly System.Reflection.FieldInfo playRate=AccessTools.Field(typeof(M),"_runSpeed");
        static readonly System.Reflection.FieldInfo gateType=AccessTools.Field(typeof(Gate),"_gateProperty");
        static readonly System.Reflection.FieldInfo spring=AccessTools.Field(typeof(Level.Traps.JumpPlatform),"_jumpPlatform");
        static float[] recentTerrain;
        internal static void AttachTerrain(State s){
            if(s.segments==null && s.room==previousRoom && s.map==previousMap && s.frame-lastSample<230)s.segments=recentTerrain;
        }
        static int previousRoom=-1;
        static int lastSample=-1000;
        static string previousMap=null;
        static string ItemKey(Item gear) {
            return gear==null ? "" : gear.name+"|"+gear.keyword1+"|"+gear.keyword2+"|"+gear.rarity;
        }
        static void Terrain(State s,Character p){
            if(s.bounds==null||s.bounds.Length!=4||string.IsNullOrEmpty(s.map))return;
            if(s.frame!=0 && s.room==previousRoom && s.map==previousMap && s.frame-lastSample<221)return;
            previousRoom=s.room;previousMap=s.map;lastSample=s.frame;
            var pads=new List<float>();
            foreach(var pad in QueryAudit.Of<Level.Traps.JumpPlatform>("Field")){
                if(!pad.isActiveAndEnabled)continue;
                var plate=spring.GetValue(pad) as Collider2D;
                if(plate!=null&&plate.enabled){var pb=plate.bounds;pads.Add(pb.center.x);pads.Add(pb.max.y+.027f);pads.Add(pb.size.x);}
            }
            s.springs=pads.ToArray();
            var boxes=new List<float>();var hazards=new List<string>();
            foreach(Type ty in new Type[]{typeof(Level.Traps.SpikeTrap),typeof(Level.Traps.ThornTrap2),typeof(Level.Traps.ThornTrap),typeof(Level.Traps.PoisonSwamp)}){
                var field=ty.GetField("_range",System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic)??ty.GetField("_collider",System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic);
                if(field==null)continue;
                foreach(var tr in QueryAudit.Of(ty,"Field")){
                    var c=field.GetValue(tr) as Collider2D;if(!c)continue;
                    var bp=c.bounds;var box=c as BoxCollider2D;
                    if(bp.size.x<.05f&&box){
                        var span=box.transform.TransformVector(box.size);
                        bp=new Bounds(box.transform.TransformPoint(box.offset),new Vector3(Math.Abs(span.x),Math.Abs(span.y),0));
                    }
                    if(bp.size.x<.05f)continue;
                    boxes.AddRange(new[]{bp.min.x,bp.min.y,bp.max.x,bp.max.y});hazards.Add(ty.Name);
                }
            }
            s.spikes=boxes.ToArray();s.hazards=hazards.ToArray();
            var cc=p.movement.controller;
            int a=cc.terrainMask.value,b=cc.oneWayPlatformMask.value;
            var lines=new List<float>();var rides=new List<float>();
            var shapes=new List<string>();
            var area=Physics2D.OverlapAreaAll(new Vector2(s.bounds[0]-3,s.bounds[1]-3),new Vector2(s.bounds[2]+3,s.bounds[3]+23),a|b);
            foreach(var c in area) {
                if(!c.enabled || !c.gameObject.activeInHierarchy)continue;
                int k=(b & (1<<c.gameObject.layer))!=0 ? 2:1;
                var trigger=c.GetComponent<Level.Traps.PlatformInvoker>();
                if(trigger!=null&&trigger.isActiveAndEnabled && c.GetComponent<Level.DynamicPlatform>()!=null){
                    Bounds platform=c.bounds;
                    rides.AddRange(new[]{platform.center.x,platform.max.y+.027f,platform.size.x});
                }
                if(shapes.Count<160)shapes.Add(c.GetType().Name+"|"+c.gameObject.name+"|"+k+"|"+c.isTrigger);
                var box=c as BoxCollider2D;
                if(box!=null) {
                    var bd=box.bounds;
                    float l=bd.min.x,r=bd.max.x,u=bd.max.y,d=bd.min.y;
                    lines.AddRange(new float[]{l,r,u,k});
                    if(k==1)lines.AddRange(new float[]{l,r,d,-1,d,u,l,3,d,u,r,3});
                    continue;
                }
                var poly=c as PolygonCollider2D;
                var composite=c as CompositeCollider2D;
                var edge=c as EdgeCollider2D;
                if(poly!=null){
                    for(int i=0;i<poly.pathCount;i++) Outline(c,poly.GetPath(i),true,k,lines);
                } else if(edge!=null) Outline(c,edge.points,false,k,lines);
                else if(composite!=null){
                    for(int i=0;i<composite.pathCount;i++){
                        var points=new Vector2[composite.GetPathPointCount(i)];
                        composite.GetPath(i,points);
                        Outline(c,points,true,k,lines);
                    }
                }
                if(lines.Count>24000)break;
            }
            s.segments=recentTerrain=lines.ToArray();s.tiles=shapes.ToArray();s.launchers=rides.ToArray();
        }
        static void Outline(Collider2D c,Vector2[] points,bool closed,int kind,List<float> lines) {
            int n=points.Length;
            for(int j=0;j<(closed?n:n-1);j++){
                Vector2 a=c.transform.TransformPoint(points[j]+c.offset);
                Vector2 b=c.transform.TransformPoint(points[(j+1)%n]+c.offset);
                var v=(a+b)*.5f;
                if(Math.Abs(a.y-b.y)<.06f&&Math.Abs(a.x-b.x)>.05f){
                    bool bottom=kind==1&&c.OverlapPoint(v+Vector2.up*.07f);
                    if(kind==1 && c is EdgeCollider2D && !bottom) {
                        var h=Physics2D.Raycast(v+Vector2.up*.09f,Vector2.down,.17f,1<<c.gameObject.layer);
                        bottom=h.collider!=c;
                    }
                    lines.AddRange(new float[]{Math.Min(a.x,b.x),Math.Max(a.x,b.x),v.y,bottom?-1:kind});
                } else if(Math.Abs(a.x-b.x)<.06f&&Math.Abs(a.y-b.y)>.05f&&kind==1){
                    lines.AddRange(new float[]{Math.Min(a.y,b.y),Math.Max(a.y,b.y),v.x,3});
                }
            }
        }
        static void Cues(State s,Character[] enemies){
            var row=new List<float>();var kinds=new List<string>();var axes=new List<float>();
            s.enemyTiming=new float[enemies.Length*3];
            for(int j=0;j<enemies.Length;j++){
                var e=enemies[j];var m=e.runningMotion;if(m==null)continue;
                var rate=(float)playRate.GetValue(m)*e.chronometer.animation.deltaTime;
                int z=3*j;
                s.enemyTiming[z]=m.time;s.enemyTiming[z+1]=m.length;s.enemyTiming[z+2]=rate;
                if(rate<=0||rate>3||float.IsNaN(rate))continue;
                var actions=sequence.GetValue(m) as Array;
                if(actions==null)continue;
                foreach(var info in actions){
                    if(info==null)continue;
                    float ticks=((float)Trigger.GetValue(info,null)-m.time)/rate;
                    if(ticks< -8||ticks>22)continue;
                    var op=Op.GetValue(info,null); if(op==null)continue;
                    string name=op.GetType().Name;
                    if(!(name.Contains("Attack")||name.Contains("Fire")||name.Contains("Charge")||name.Contains("Projectile")||name.Contains("Dash")||name.Contains("Run")||name.Contains("Summon")))continue;
                    Collider2D hit=null;
                    var ia=op as A.InstantAttack; if(ia!=null)hit=ia.range;
                    var ia2=op as A.InstantAttack2; if(ia2!=null)hit=ia2.range;
                    var sa=op as A.SweepAttack; if(sa!=null)hit=ContactLog.Hitbox(sa);
                    var sa2=op as A.SweepAttack2; if(sa2!=null)hit=sa2.range;
                    Bounds bounds=new Bounds(e.transform.position,Vector3.zero);
                    if(hit!=null){
                        bounds=hit.bounds;
                        if(bounds.size.x<.001f){
                            var bc=hit as BoxCollider2D;var circ=hit as CircleCollider2D;
                            Vector2 size=bc!=null?bc.size:(circ!=null?Vector2.one*circ.radius*2f:Vector2.zero);
                            Vector3 dx=hit.transform.TransformVector(size.x,0,0);
                            Vector3 dy=hit.transform.TransformVector(0,size.y,0);
                            bounds=new Bounds(hit.transform.TransformPoint(hit.offset),new Vector3(Math.Abs(dx.x)+Math.Abs(dy.x),Math.Abs(dx.y)+Math.Abs(dy.y),0));
                        }
                    }
                    kinds.Add(name);Footprint.Note(axes,hit);
                    row.AddRange(new float[]{j,ticks,bounds.min.x,bounds.min.y,bounds.max.x,bounds.max.y});
                }
            }
            ActiveAttacks.Observe(s,enemies,row,kinds,axes);
            if(axes.Count>0)s.triggerAxes=axes.ToArray();
            s.triggers=row.ToArray();s.triggerKinds=kinds.ToArray();
        }
        static string PathName(Transform a){
            string name="";for(int i=0;i<6&&a!=null;i++,a=a.parent)name=a.name+"/"+name;
            return name;
        }
        static void Menu(State s) {
            if(!s.blocked&&!s.dialogue)return;
            var top=UI.Dialogue.GetCurrent();
            if(top!=null)s.dialogueName=top.GetType().Name+"/"+top.name;
            if(top is UI.GearPopup.ItemSelect){
                var slot=top.GetComponentInChildren<UI.GearPopup.ItemSelectNavigation>();
                if(slot!=null)s.menuIndex=slot.selectedItemIndex;
            }
            var sys=EventSystem.current;
            var focus=sys==null?null:sys.currentSelectedGameObject;
            if(focus!=null && focus.activeInHierarchy){
                s.focusName=PathName(focus.transform);
                var picker=focus.GetComponentInParent<UI.GearPopup.ItemSelectNavigation>();
                if(picker!=null && picker.isActiveAndEnabled)s.menuIndex=picker.selectedItemIndex;
            }
            if(s.frame%12!=0)return;
            var ui=new List<string>();
            foreach(var v in QueryAudit.Of<UI.Upgrades.UpgradeElement>("Field")){
                if(!v.isActiveAndEnabled||v.reference==null)continue;
                var button=v.selectable;
                var pt=button.transform.position;
                ui.Add(v.reference.name+"|"+v.reference.price+"|"+button.IsInteractable()+"|"+(button.gameObject==focus)+"|"+pt.x+"|"+pt.y);
            }
            s.focusOptions=ui.ToArray();
            if(s.frame%60!=0)return;
            var txt=new List<string>();
            foreach(var l in QueryAudit.Of<TMPro.TMP_Text>("Field")){
                if(!l.isActiveAndEnabled||l.color.a<.05f||String.IsNullOrEmpty(l.text)||l.text.Length>256)continue;
                if(l.canvasRenderer!=null&&l.canvasRenderer.GetInheritedAlpha()<.03f)continue;
                if(txt.Count>52)break;
                txt.Add(l.name+"|"+l.text);
            }
            s.labels=txt.ToArray();
        }
        internal static void Read(State s, Character p,Character[] enemies, InteractiveObject[] objects){
            try {
                s.normalFlag=GameData.Generic.normalEnding;
                s.resultSource=Bridge.WinOrigin;
                s.darkQuartz=GameData.Currency.darkQuartz.balance;
                if(p.health.grayHealth!=null){s.recoverable=(float)p.health.grayHealth.canHeal;s.gray=(float)p.health.grayHealth.maximum;}
                Profile.Observe(s);ItemStats.Begin(s,p);Gauge.Read(s,p);Retaliation.Read(s,p);FieldService.Track(s,p);
                s.slots=p.playerComponents.inventory.item.items.Select(x=>ItemKey(x)).ToArray();
                s.objectIds=new int[objects.Length];s.interactionModes=new string[objects.Length];s.pressHints=new string[objects.Length];s.pressKeys=new int[objects.Length];
                s.discardQuote=new int[objects.Length];s.canSalvage=new bool[objects.Length];s.stock=new string[objects.Length];s.prices=new int[objects.Length];
                s.currency=new string[objects.Length];s.mapKinds=new string[objects.Length];
                if(s.chapter=="Castle"||s.chapter=="HardmodeCastle")s.castleRoles=new string[objects.Length];
                for(int i=0;i<objects.Length;i++){
                    var a=objects[i];if(s.castleRoles!=null)s.castleRoles[i]=Pilot.CastleRole(a);
                    s.objectIds[i]=a.GetInstanceID();s.interactionModes[i]=a.interactionType.ToString();if(a is Runnables.PressInteractionInvoker)ObstacleScan.Prompt(s,i,a);
                    var g=a as DroppedGear;
                    if(g!=null && g.gear!=null && g.activated){
                        s.canSalvage[i]=g.gear.destructible;
                        if(g.gear.destructible && g.price==0 && g.gear.dropped==g)s.discardQuote[i]=g.gear.currencyByDiscard;
                        var it=g.gear as Item;
                        if(it!=null)ItemStats.Offer(it);
                        var power=g.gear as Characters.Gear.Quintessences.Quintessence;
                        if(power!=null&&!Exchange.Seen(power.name))Exchange.Record(power.name,power.activeDescription);
                        s.stock[i]=g.gear.type+"|"+(it==null?g.gear.name+"|||"+g.gear.rarity:ItemKey(it));
                        s.prices[i]=g.price;s.currency[i]=g.priceCurrency.ToString();
                    }
                    if(a is Gate && a.activated){var art=gateType.GetValue(a);if(art!=null)s.mapKinds[i]=art.GetType().GetProperty("type").GetValue(art,null).ToString();}
                    if(a.activated)MarketSensor.Read(s,a,i);
                }
                Expansion.Observe(s,objects);
                Cues(s,enemies);
                Terrain(s,p);
                Menu(s);
            }catch(Exception ex){s.sensorError=ex.GetType().Name+" "+ex.Message;}
        }
    }
}
