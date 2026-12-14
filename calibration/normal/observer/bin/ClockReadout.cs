using System;
using UnityEngine;
using Data;
using Level;
using Characters;
using Characters.Controllers;
using System.Linq;
using System.Collections.Generic;
using Characters.Projectiles;
using Characters.Actions;
using U=UnityEngine.Object;

namespace SkulGym {
    [Serializable]
    public sealed class State {
        public string offerPopup; public string[] offerText; public bool offerTextFault; public bool priceScan,priceFault; public int[] priceAmounts; public float[] pricePoints; public string menuFocus; public bool menuReadFailure; public string[] menuGraphics; public float[] menuPoints; public int mechanismSeen; public int[] mechanismIds; public string[] mechanismLabels,mechanismRoles; public float[] mechanismBoxes; public bool mechanismReadFailed; public int playerId,moveId; public float[] localSurface;
        public int[] enemyIds; public int[] enemyClockState; public int motionClockState;
        public float actorDt;
        public float[] enemyBoxes,enemyShields;
        public string[] enemyAction;
        [NonSerialized] public CombatEvent[] events;
        [NonSerialized] public Orb[] orbs;
        public int frame,room,seed,difficulty,stage,path,node,kills,bossKills,gold,bones,quartz,revives,stages,paths;
        public string[] tech;
        public string[] route;
        public int clues,wins,hiddenClear;
        public bool hiddenDoor,hiddenSeen,emperorCleared;
        public float dt;
        public int unityFrame,bindFrame,held,pressed,released,sampled,airJumpCount;
        public int desired;
        public bool hasLooseHead;
        public float looseX,looseY;
        public float lastDx;
        public float footX,footY,halfWidth,bodyHeight,unityDt;
        public bool wallLeft,wallRight,ceiling,hasCollider,hasMotion,hasDash,hasInvulnerability,invulnerability;
        public string motionObject,motionClip,actionType;
        public string[] runningTypes,enemyMotionClips;
        public bool hasEvasion,evasion;
        public string contactSource;
        public float hpBeforeContact,hpAfterContact;
        public bool rookie,blocked,cleared;
        public string chapter,map,outcome,skull;
        public int[] traits;
        public float x,y,vx,vy,hp,maxHp,damage,taken;
        public bool grounded;
        public int facing,enemyCount,projectileCount,objectCount,clearedLevel;
        public float shield,swapCd,essenceCd,skill1Cd,skill2Cd,dashCd,motionTime;
        public bool combat,swapReady,skill1Ready,skill2Ready,dashReady,dialogue,hasEssence;
        public string nextSkull,essence,skill1,skill2,motion;
        public string[] items,upgrades,enemyNames,enemyMotions,objectNames,exitTypes;
        public float[] enemies,objects,projectiles,rays,bounds;
    }
    internal static class Sensors {
        public static State Read(LevelManager l,int frame,int room,string outcome) {
            var s=new State {frame=frame,room=room,outcome=outcome,seed=GameData.Save.instance.randomSeed,
                difficulty=GameData.HardmodeProgress.hardmode?GameData.HardmodeProgress.hardmodeLevel:-1,
                rookie=GameData.Settings.easyMode, traits=Setup.Levels(),kills=GameData.Progress.kills,
                bossKills=GameData.Progress.bossKills,revives=GameData.Progress.revive,damage=GameData.Progress.totalDamage,
                taken=GameData.Progress.totalTakingDamage,gold=GameData.Currency.gold.balance,
                bones=GameData.Currency.bone.balance,quartz=GameData.Currency.heartQuartz.balance,
                blocked=PlayerInput.blocked.value};
            var chapter=l.currentChapter;
            s.clearedLevel=GameData.HardmodeProgress.clearedLevel;
            s.wins=GameData.HardmodeProgress.clearedCount;
            var defense=GameData.HardmodeProgress.instance.demonCastleDefense;
            for(int i=0;i<6;i++)
                if(defense.GetHiddenBossClues((Hardmode.DCDefense.HiddenBossClues.Type)i))s.clues|=1<<i;
            s.hiddenDoor=defense.openedHiddenBossDoor;
            s.hiddenSeen=defense.encounteredHiddenBoss;
            s.hiddenClear=defense.hiddenBossClearedLevel;
            s.emperorCleared=defense.emperorCleared;
            s.dialogue=UI.Dialogue.anyDialogueOpened;
            var tech=new System.Collections.Generic.List<string>();
            foreach(var t in GameData.HardmodeProgress.activated)if(t.Value.value)tech.Add(t.Key.ToString());
            s.tech=tech.ToArray();
            s.dt=Chronometer.global.deltaTime;
            if(chapter!=null) {
                s.stages=chapter.stages.Length;
                var data=chapter.currentStage as StageInfo;
                if(data!=null && data._path!=null)s.paths=data._path.Length;
                s.chapter=chapter.type.ToString(); s.stage=chapter.stageIndex;
                var stage=chapter.currentStage;
                if(stage!=null){s.path=stage.pathIndex;s.node=(int)stage.nodeIndex;}
                if(stage!=null){
                    if(data!=null && data._path!=null)
                        s.route=data._path.Select(pair=>Route(pair.Item1)+"|"+Route(pair.Item2)).ToArray();
                    else {
                        var route=new List<string>();
                        if(stage is CustomStageInfo) {
                            var path=HarmonyLib.AccessTools.Method(stage.GetType(),"GetPathAt");
                            for(int i=0;i<16;i++){
                                var pair=(ValueTuple<PathNode,PathNode>)path.Invoke(stage,new object[]{i});
                                string label=Route(pair.Item1);
                                if(label=="")break;
                                route.Add(label);
                            }
                        }
                        s.route=route.ToArray();
                        s.paths=s.route.Length;
                    }
                    var next=stage.nextMapPath;
                    s.exitTypes=new string[]{Exit(next.Item1),Exit(next.Item2)};
                }
                var map=chapter.map;
                if(map!=null){
                    s.map=map.name;
                    var b=map.bounds;
                    s.bounds=new float[]{b.min.x,b.min.y,b.max.x,b.max.y};
                    s.cleared=map.waveContainer!=null && map.waveContainer.state==EnemyWaveContainer.State.Empty;
                }
            }
            var player=l.player;
            if(player!=null){
                var p=player.transform.position;
                s.x=p.x;s.y=p.y;
                s.hp=(float)player.health.currentHealth;s.maxHp=(float)player.health.maximumHealth;
                s.grounded=player.movement.isGrounded;
                s.vx=player.movement.velocity.x;s.vy=player.movement.verticalVelocity;
                var skull=player.playerComponents.inventory.weapon.current;
                if(skull!=null)s.skull=skull.name;
                ReadPlayer(s,player);
                World(s,player);
            }
            return s;
        }
        static string Exit(PathNode n){return n==null || n.reference==null ? "" : n.gate.ToString()+"/"+n.reward.ToString();}
        static string Route(PathNode n){return n==null || n.reference==null ? "" : n.reference.path+"/"+n.gate.ToString();}
        static float Direction(Character c){return c.lookingDirection==Character.LookingDirection.Left?-1:1;}
        static void ReadPlayer(State s,Character p) {
            s.hasEvasion=p.evasion!=null;
            if(s.hasEvasion)s.evasion=p.evasion.value;
            s.unityFrame=Time.frameCount;
            s.unityDt=Time.deltaTime;
            s.bindFrame=Bridge.bindFrame;
            s.held=Bridge.held;s.pressed=Bridge.pressed;s.released=Bridge.released;s.sampled=Bridge.sampled;
            s.airJumpCount=p.movement.currentAirJumpCount;
            s.desired=p.desiringLookingDirection==Character.LookingDirection.Left?-1:1;
            s.lastDx=p.movement.lastDirection.x;
            var loose=SkulHeadToTeleport.instance;
            if(loose!=null && loose.gameObject.activeInHierarchy){
                s.hasLooseHead=true;s.looseX=loose.transform.position.x;s.looseY=loose.transform.position.y;
            }
            var collisions=p.movement.controller.collisionState;
            s.wallLeft=collisions.left;s.wallRight=collisions.right;s.ceiling=collisions.above;
            s.hasCollider=p.collider!=null;
            if(s.hasCollider) {
                var b=p.collider.bounds;
                s.footX=b.center.x; s.footY=b.min.y;
                s.halfWidth=b.extents.x;s.bodyHeight=b.size.y;
            }
            s.hasInvulnerability=p.invulnerable!=null;
            if(s.hasInvulnerability)s.invulnerability=p.invulnerable.value;
            s.runningTypes=p.actions.Where(z=>z!=null && z.running).Select(z=>z.type.ToString()).ToArray();
            s.combat=p.playerComponents.combatDetector.inCombat;
            s.facing=(int)Direction(p);
            if(p.health.shield!=null)s.shield=(float)p.health.shield.amount;
            var a=p.runningMotion;
            s.hasMotion=a!=null;
            if(a!=null){
                s.motion=a.key; s.motionTime=MotionClock.Read(a.normalizedTime,out s.motionClockState);
                s.motionObject=a.name;
                if(a.action!=null)s.actionType=a.action.type.ToString();
                if(a.animationInfo!=null && a.animationInfo.defaultClip!=null)
                    s.motionClip=a.animationInfo.defaultClip.name;
            }
            var inv=p.playerComponents.inventory;
            s.swapReady=inv.weapon.next!=null && inv.weapon.swapReady;
            s.swapCd=inv.weapon.reaminCooldownPercent;
            if(inv.weapon.next!=null)s.nextSkull=inv.weapon.next.name;
            s.items=inv.item.items.Where(i=>i!=null).Select(i=>i.name).ToArray();
            s.upgrades=inv.upgrade.upgrades.Where(i=>i!=null).Select(i=>i.name+"/"+i.level).ToArray();
            var q=inv.quintessence.items.FirstOrDefault(i=>i!=null);
            if(q!=null){s.essence=q.name;s.hasEssence=true;if(q.cooldown!=null)s.essenceCd=q.cooldown.remainPercent;}
            var w=inv.weapon.polymorphOrCurrent;
            if(w!=null && w.currentSkills!=null){
                for(int i=0;i<Math.Min(w.currentSkills.Count,2);i++){
                    var sk=w.currentSkills[i];
                    if(sk==null || sk.action==null)continue;
                    var cd=sk.action.cooldown;
                    float left=cd==null?0:cd.remainPercent;
                    if(i==0){s.skill1=sk.key;s.skill1Ready=sk.action.canUse;s.skill1Cd=left;}
                    else{s.skill2=sk.key;s.skill2Ready=sk.action.canUse;s.skill2Cd=left;}
                }
            }
            foreach(var act in p.actions)if(act!=null && act.type==Characters.Actions.Action.Type.Dash){
                s.hasDash=true;s.dashReady=act.canUse;s.dashCd=act.cooldown==null?0:act.cooldown.remainPercent;break;
            }
        }
        // Flat rows sorted by squared distance. The Python client pads missing rows.
        static void World(State s,Character p){
            Vector2 origin=p.transform.position;
            var foes=U.FindObjectsOfType<Character>().Where(c=>c!=null && c!=p && c.health!=null &&
                !c.health.dead && c.type!=Character.Type.Player && c.type!=Character.Type.PlayerMinion &&
                c.gameObject.activeInHierarchy).OrderBy(c=>((Vector2)c.transform.position-origin).sqrMagnitude).ToArray();
            s.enemyCount=foes.Length;
            Telemetry.Sample(s,p,foes);
            int n=Math.Min(24,foes.Length);
            s.enemyNames=new string[n];s.enemyMotions=new string[n];s.enemies=new float[n*13];
            s.enemyMotionClips=new string[n];s.enemyClockState=new int[n];
            for(int i=0;i<n;i++){
                var c=foes[i];
                var m=c.runningMotion;
                s.enemyNames[i]=c.key.ToString();s.enemyMotions[i]=m==null?"":m.key;
                if(m!=null && m.animationInfo!=null && m.animationInfo.defaultClip!=null)
                    s.enemyMotionClips[i]=m.animationInfo.defaultClip.name;
                Vector2 d=(Vector2)c.transform.position-origin;
                Vector2 v=c.movement==null?Vector2.zero:c.movement.velocity;
                Vector2 size=c.collider==null?Vector2.zero:(Vector2)c.collider.bounds.size;
                int k=13*i;
                var r=s.enemies;
                r[k]=d.x;r[k+1]=d.y;r[k+2]=v.x;r[k+3]=v.y;
                r[k+4]=(float)c.health.currentHealth;r[k+5]=(float)c.health.maximumHealth;
                r[k+6]=Direction(c);r[k+7]=(int)c.type;r[k+8]=size.x;r[k+9]=size.y;
                r[k+10]=m==null?0:MotionClock.Read(m.normalizedTime,out s.enemyClockState[i]);r[k+11]=c.stunedOrFreezed?1:0;r[k+12]=c.invulnerable!=null && c.invulnerable.value?1:0;
            }
            var shots=U.FindObjectsOfType<Projectile>().Where(a=>a!=null && a.isActiveAndEnabled && a.owner!=p &&
                (a.owner==null || a.owner.type!=Character.Type.PlayerMinion)).OrderBy(a=>((Vector2)a.transform.position-origin).sqrMagnitude).ToArray();
            s.projectileCount=shots.Length;n=Math.Min(32,shots.Length);
            s.projectiles=new float[n*6];
            for(int i=0;i<n;i++){
                var a=shots[i];
                Vector2 d=(Vector2)a.transform.position-origin;
                Vector2 v=a.direction*a.speed;
                var r=s.projectiles;int k=i*6;
                r[k]=d.x;r[k+1]=d.y;r[k+2]=v.x;r[k+3]=v.y;
                r[k+4]=a.collider==null?0:a.collider.bounds.extents.magnitude;r[k+5]=a.baseDamage;
            }
            var objects=U.FindObjectsOfType<InteractiveObject>().Where(o=>o!=null && o.isActiveAndEnabled).
                OrderBy(o=>((Vector2)o.transform.position-origin).sqrMagnitude).ToArray();
            s.objectCount=objects.Length;n=Math.Min(24,objects.Length);
            s.objects=new float[n*6];s.objectNames=new string[n];
            for(int i=0;i<n;i++){
                var o=objects[i];
                Vector2 d=(Vector2)o.transform.position-origin;
                s.objectNames[i]=o.GetType().Name+"/"+(o.transform.parent==null?"":o.transform.parent.name+"/")+o.name;
                var r=s.objects;int k=i*6;
                r[k]=d.x;r[k+1]=d.y;r[k+2]=o.interactable?1:0;r[k+3]=o.activated?1:0;
                r[k+4]=o.popupVisible?1:0;r[k+5]=o is Gate?1:0;
            }
            var cc=p.movement.controller;
            VisibleMechanisms.Read(s); VisibleMenu.Read(s); VisibleStock.Read(s); s.localSurface=Surface.Scan(p.collider.bounds.center,cc.terrainMask.value,cc.oneWayPlatformMask.value); s.rays=new float[16];
            for(int i=0;i<16;i++){
                float theta=i*Mathf.PI/8f;
                var direction=new Vector2(Mathf.Cos(theta),Mathf.Sin(theta));
                int layers=cc.terrainMask.value | (direction.y < -0.01f ? cc.oneWayPlatformMask.value:0);
                var hit=Physics2D.Raycast(p.collider.bounds.center,direction,16f,layers);
                s.rays[i]=hit.collider==null?16f:hit.distance;
            }
        }
    }
}


