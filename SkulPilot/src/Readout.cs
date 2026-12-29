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
    public sealed partial class State {
        public long[] observerTotals,scanTotals,readoutGate,inputWait,enumerationAudit; public bool doorRead,doorReadFailure,bodySample,bodyFailure; public string[] bodyLabels,drawnPose; public float[] bodyInfo; public string[] doorSprites; public float[] doorPoints; public string offerPopup; public string[] offerText; public bool offerTextFault; public bool priceScan,priceFault; public int[] priceAmounts; public float[] pricePoints; public string menuFocus; public bool menuReadFailure; public string[] menuGraphics; public float[] menuPoints; public int mechanismSeen; public int[] mechanismIds; public string[] mechanismLabels,mechanismRoles; public float[] mechanismBoxes; public bool mechanismReadFailed; public int playerId,moveId; public float[] localSurface;
        public int[] enemyIds; public int[] enemyClockState; public int motionClockState;
        public float actorDt;
        public float[] enemyBoxes,enemyShields;
        public string[] enemyAction;
        public string[] currency,availableTech,unlocked,techTable; public string[] inscriptions;
        public int awakenCost,otherCost,interacting;public string rank,otherRank,category,otherSkills; public string why; public bool stop;
        
        public string[] displayIcons; public int darkQuartz; public int frame,room,seed,difficulty,stage,path,node,kills,bossKills,gold,bones,quartz,revives,stages,paths;
        public string[] tech;
        public string[] route;
        public int clues,wins,hiddenClear;
        public bool hiddenDoor,hiddenSeen,emperorCleared;
        public float dt;
        public int unityFrame,bindFrame,held,pressed,released,sampled,airJumpCount;
        public int desired;
        public string essenceRank;
        public bool hasLooseHead;
        public float looseX,looseY;
        public float lastDx;
        public float footX,footY,halfWidth,bodyHeight,unityDt;
        public bool wallLeft,wallRight,ceiling,hasCollider,hasMotion,hasDash,hasInvulnerability,invulnerability;
        public string motionObject,motionClip,actionType;
        public bool repeatedBasic,basicReady;
        public string[] runningTypes,enemyMotionClips;
        public bool hasEvasion,evasion,transformed,nativeJump;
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
        public static State Read(LevelManager l,int frame,int room,string outcome,bool consume=true) {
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
            s.dt=Chronometer.global.deltaTime;s.stop=Pilot.End;s.resultSource=Bridge.WinOrigin;
            if(chapter!=null) {
                s.stages=chapter.stages.Length;
                var data=chapter.currentStage as StageInfo;
                s.chapter=chapter.type.ToString();s.stage=chapter.stageIndex;var stage=chapter.currentStage; if(stage!=null){s.path=stage.pathIndex;s.node=(int)stage.nodeIndex;} var map=chapter.map;
                if(map!=null){
                    s.map=map.name;
                    var b=map.bounds;
                    s.bounds=new float[]{b.min.x,b.min.y,b.max.x,b.max.y};
                    s.cleared=map.waveContainer!=null && map.waveContainer.state==EnemyWaveContainer.State.Empty;
                    s.claimableReward=map.mapReward!=null&&map.mapReward.hasReward&&map.mapReward.activated;
                }
            }
            Rescues.Read(s);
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
                World(s,player,consume);
                if(chapter!=null&&chapter.map!=null)SceneGoals.Read(s,chapter.map);
                SceneSurvey.Read(s);
            }
            return s;
        }
        static string Exit(PathNode n){return n==null || n.reference==null ? "" : n.gate.ToString()+"/"+n.reward.ToString();}
        static string Route(PathNode n){return n==null || n.reference==null ? "" : n.reference.path+"/"+n.gate.ToString();}
        static float Direction(Character c){return c.lookingDirection==Character.LookingDirection.Left?-1:1;}
        static readonly System.Reflection.FieldInfo inputMode=HarmonyLib.AccessTools.Field(typeof(Characters.Actions.Action),"_inputMethod");
        static readonly Dictionary<int,bool> automatic=new Dictionary<int,bool>();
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
                s.motion=a.key; s.motionTime=Finite(a.normalizedTime);
                s.motionObject=a.name;
                if(a.action!=null)s.actionType=a.action.type.ToString();
                if(a.animationInfo!=null && a.animationInfo.defaultClip!=null)
                    s.motionClip=a.animationInfo.defaultClip.name;
            }
            var inv=p.playerComponents.inventory;
            if(inv.synergy!=null && inv.synergy.inscriptions!=null){
                if(s.frame%24==0 || s.frame==0 || s.dialogue){
                    var ins=new List<string>();
                    foreach(var row in inv.synergy.inscriptions.Array)if(row!=null && row.steps!=null){
                        if(row.count==0 && row.bonusCount==0 && s.frame%1200!=0)continue;
                        ins.Add(row.key+"|"+row.count+"|"+row.bonusCount+"|"+row.step+"|"+String.Join(",",row.steps.Select(step=>step.ToString()).ToArray()));
                    }
                    s.inscriptions=ins.ToArray();
                }
            }
            s.swapReady=inv.weapon.next!=null && inv.weapon.swapReady;
            s.swapCd=Finite(inv.weapon.reaminCooldownPercent);
            if(inv.weapon.next!=null){
                var b=inv.weapon.next;
                s.nextSkull=b.name;s.otherRank=b.rarity.ToString();
                if(s.otherRank!="Legendary"&&b.nextLevelReference!=null)s.otherCost=Settings.instance.bonesToUpgrade[b.rarity];
                if(b.currentSkills!=null)s.otherSkills=String.Join(",",b.currentSkills.Where(z=>z!=null).Select(z=>z.key).ToArray());
            }
            if(inv.weapon.current!=null) {if(inv.weapon.current.rarity.ToString()!="Legendary"&&inv.weapon.current.nextLevelReference!=null)s.awakenCost=Settings.instance.bonesToUpgrade[inv.weapon.current.rarity];
                s.rank=inv.weapon.current.rarity.ToString();s.category=inv.weapon.current.category.ToString();}
            s.items=inv.item.items.Where(i=>i!=null).Select(i=>i.name).ToArray();
            s.upgrades=inv.upgrade.upgrades.Where(i=>i!=null).Select(i=>i.name+"/"+i.level).ToArray();
            var q=inv.quintessence.items.FirstOrDefault(i=>i!=null);
            if(q!=null){s.essence=q.name;s.essenceRank=q.rarity.ToString();s.hasEssence=true;if(!Exchange.Seen(q.name))Exchange.Record(q.name,q.activeDescription);if(q.cooldown!=null)s.essenceCd=Finite(q.cooldown.remainPercent);}
            s.transformed=inv.weapon.polymorphWeapon!=null;
            if(s.transformed)foreach(var act in p.actions){
                if(act!=null && act.isActiveAndEnabled && act.button==Characters.Controllers.Button.Jump){s.nativeJump=true;break;}
            }
            JumpWitness.Observe(s,p);
            CharacterRates.Observe(s,p);
            var w=inv.weapon.polymorphOrCurrent;
            if(w!=null && w.currentSkills!=null){
                for(int i=0;i<Math.Min(w.currentSkills.Count,2);i++){
                    var sk=w.currentSkills[i];
                    if(sk==null || sk.action==null)continue;
                    var cd=sk.action.cooldown;
                    float left=cd==null?0:Finite(cd.remainPercent);
                    if(i==0){s.skill1=sk.key;s.skill1Ready=sk.action.canUse;s.skill1Cd=left;}
                    else{s.skill2=sk.key;s.skill2Ready=sk.action.canUse;s.skill2Cd=left;}
                }
            }
            // Consult the actual active action's input semantics. A single
            // press and a continuously held button need different timing.
            if(s.frame==0)automatic.Clear();
            foreach(var a0 in p.actions){
                if(a0==null||!a0.isActiveAndEnabled||a0.type!=Characters.Actions.Action.Type.BasicAttack||
                   a0.button!=Characters.Controllers.Button.Attack||!(a0 is Characters.Actions.NonblockAction))continue;
                bool continuous;
                int id=a0.GetInstanceID();
                if(!automatic.TryGetValue(id,out continuous))
                    automatic[id]=continuous=inputMode!=null&&inputMode.GetValue(a0).ToString()=="TryStartIsPressed";
                if(!continuous)continue;
                s.repeatedBasic=true;s.basicReady|=a0.canUse;
            }
            // Both skulls' actions stay registered. Only the active controller can actually dash.
            foreach(var act in p.actions)if(act!=null && act.isActiveAndEnabled && act.type==Characters.Actions.Action.Type.Dash){
                var cd=act.cooldown;float wait=cd==null?0:Finite(cd.remainPercent);
                s.dashCd=s.hasDash?Math.Min(wait,s.dashCd):wait;
                s.hasDash=true;s.dashReady|=act.canUse;
            }
        }
        // Flat rows sorted by squared distance. The Python client pads missing rows.
        static float Finite(float t){return float.IsNaN(t)||float.IsInfinity(t)?0:t;}
        static CharacterInteraction interaction;
        static void World(State s,Character p,bool consume){
            LiveObjects.Refresh(s.frame,s.room);
            if(interaction==null||s.frame==0)interaction=p.GetComponentInChildren<CharacterInteraction>()??U.FindObjectOfType<CharacterInteraction>();
            var actors=LiveObjects.Actors;var bullets=LiveObjects.Bullets;var props=LiveObjects.Props;
            Vector2 origin=p.transform.position;
            var foes=actors.Where(c=>c!=null && c!=p && c.health!=null &&
                !c.health.dead && c.type!=Character.Type.Player && c.type!=Character.Type.PlayerMinion &&
                c.gameObject.activeInHierarchy).OrderBy(c=>((Vector2)c.transform.position-origin).sqrMagnitude).ToArray();
            s.enemyCount=foes.Length;
            s.enemyIds=Array.ConvertAll(foes,c=>c.GetInstanceID());s.enemyBoxes=new float[4*foes.Length];
            int n=foes.Length;
            s.enemyNames=new string[n];s.enemyMotions=new string[n];s.enemies=new float[n*13];
            s.enemyBodies=new string[n];s.enemyMotionClips=new string[n];s.enemyClockState=new int[n];
            for(int i=0;i<n;i++){
                var c=foes[i];s.enemyBodies[i]=c.name;
                var bb=c.collider==null?new Bounds(c.transform.position,Vector3.zero):c.collider.bounds;
                s.enemyBoxes[i*4]=bb.min.x;s.enemyBoxes[i*4+1]=bb.min.y;s.enemyBoxes[i*4+2]=bb.max.x;s.enemyBoxes[i*4+3]=bb.max.y;
                var m=c.runningMotion;
                s.enemyNames[i]=c.key.ToString();if(s.enemyNames[i]=="Yggdrasil"){Hands.Read(s);if(ThreatTrace.Active)s.observedSource=s.enemyIds[i];}s.enemyMotions[i]=m==null?"":m.key;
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
                r[k+10]=m==null?0:Finite(m.normalizedTime);r[k+11]=c.stunedOrFreezed?1:0;r[k+12]=c.invulnerable!=null && c.invulnerable.value?1:0;
            }
            var shots=bullets.Where(a=>a!=null && a.isActiveAndEnabled && a.owner!=p &&
                (a.owner==null || a.owner.type!=Character.Type.PlayerMinion)).OrderBy(a=>((Vector2)a.transform.position-origin).sqrMagnitude).ToArray();
            Targets.Observe(s,foes);Protection.Read(s,foes);Performance.Read(s,p);Supports.Observe(s,foes);ContactLog.Observe(s,foes,shots,consume);s.projectileCount=shots.Length;n=shots.Length;
            s.projectiles=new float[n*6];s.orbSizes=new float[n*2];
            for(int i=0;i<n;i++){
                var a=shots[i];
                Vector2 d=(Vector2)a.transform.position-origin;
                Vector2 v=a.direction*a.speed;
                var r=s.projectiles;int k=i*6;
                r[k]=d.x;r[k+1]=d.y;r[k+2]=v.x;r[k+3]=v.y;
                var shape=a.collider;
                r[k+4]=shape==null?0:shape.bounds.extents.magnitude;r[k+5]=a.baseDamage;
                if(shape!=null){
                    var bb=shape.bounds;
                    if(bb.size.x>.001f){
                        s.orbSizes[2*i]=bb.extents.x;s.orbSizes[2*i+1]=bb.extents.y;
                    }else{
                        var bx=shape as BoxCollider2D;var cr=shape as CircleCollider2D;
                        Vector2 hitSize=bx!=null?bx.size:cr!=null?Vector2.one*(2*cr.radius):Vector2.zero;
                        Vector3 qx=shape.transform.TransformVector(hitSize.x,0,0);
                        Vector3 qy=shape.transform.TransformVector(0,hitSize.y,0);
                        s.orbSizes[2*i]=.5f*(Math.Abs(qx.x)+Math.Abs(qy.x));
                        s.orbSizes[2*i+1]=.5f*(Math.Abs(qx.y)+Math.Abs(qy.y));
                    }
                }
            }
            var objects=props.Where(o=>o!=null && o.isActiveAndEnabled).
                OrderBy(o=>((Vector2)o.transform.position-origin).sqrMagnitude).ToArray();
            Castle.Read(s,objects); Field.Read(s,p,foes,objects); s.objectCount=objects.Length;n=objects.Length;
            s.objects=new float[n*6];s.objectNames=new string[n];
            for(int i=0;i<n;i++){
                var o=objects[i];if(interaction!=null&&interaction.IsInteracting(o))s.interacting=o.GetInstanceID();
                Vector2 d=(Vector2)o.transform.position-origin;
                s.objectNames[i]=o.GetType().Name+"/"+(o.transform.parent==null?"":o.transform.parent.name+"/")+o.name;
                if(o.GetType().Name=="InteractionInvoker"){
                    // Keep routing cues, never disclose the contents of indistinguishable challenge props.
                    var label=s.objectNames[i];
                    if(label.Contains("Spawn - ")||label.Contains("Damage Small")||label.Contains("Damage Large")||label.Contains("Minor Resources")||label.StartsWith("InteractionInvoker/Key/"))
                        s.objectNames[i]="InteractionInvoker/Unknown/Interaction";
                }
                var r=s.objects;int k=i*6;
                r[k]=d.x;r[k+1]=d.y;r[k+2]=o.interactable?1:0;r[k+3]=o.activated?1:0;
                r[k+4]=o.popupVisible?1:0;r[k+5]=o is Gate?1:0;
            }
        }
    }
}
