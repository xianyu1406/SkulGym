using System;
using UnityEngine;
using Data;
using Level;
using Level.Npc;
using HarmonyLib;
using U=UnityEngine.Object;

namespace SkulGym {
    public sealed partial class State {
        public int rescued,freedHere,rescueNearby,castleServices;
        public float prisonX,prisonY;
        public bool prisonActive;
    }
    // A receipt is generated only by the game's own rescue event.
    // Previously earned bits are restored before level creation and are excluded
    // from this run's event count. All cage interactions use regular player input.
    internal static class Rescues {
        static bool observing;
        static int acquired,room=-1,scan=-90,lookup=-120;
        static RescuableNpc[] list;
        static readonly System.Reflection.FieldInfo code=AccessTools.Field(typeof(RescuableNpc),"_npcType");
        static readonly System.Reflection.FieldInfo cage=AccessTools.Field(typeof(RescuableNpc),"_cage");
        public static int Flag(NpcType type){
            int i=(int)type-1;
            return i<0||i>=4?0:1<<i;
        }
        public static void Restore(int previous){
            observing=false;acquired=0;room=-1;scan=lookup=-240;list=null;
            if(previous<0||previous>=16)throw new ArgumentOutOfRangeException("rescued");
            for(int n=1;n<=4;n++){
                var role=(NpcType)n;
                if((previous&Flag(role))!=0)GameData.Progress.SetRescued(role,true);
            }
            if(Status()!=previous)throw new InvalidOperationException("Rescue profile readback");
        }
        public static void Start(){observing=true;}
        public static void Completed(NpcType who,bool value){
            if(observing && value && Flag(who)!=0 && GameData.Progress.GetRescued(who))acquired|=Flag(who);
        }
        static int Status(){
            int value=0;
            for(int n=1;n<=4;n++)if(GameData.Progress.GetRescued((NpcType)n))value|=1<<(n-1);
            return value;
        }
        static int visible;
        public static void Read(State s){
            s.rescued=Status();s.freedHere=acquired;
            if(s.chapter=="Castle"||s.chapter=="HardmodeCastle"){
                if(s.frame==0||s.frame-lookup>=36){
                    visible=0;lookup=s.frame;
                    foreach(var actor in QueryAudit.Of<InteractiveObject>("Rescues")){
                        if(!actor.isActiveAndEnabled)continue;
                        if(actor is Fox)visible|=1;
                        if(actor is Ogre)visible|=2;
                        if(actor is Druid)visible|=4;
                        if(actor is DeathKnight)visible|=8;
                    }
                }
                s.castleServices=visible;return;
            }
            if(s.difficulty>=0||s.rescued==15 || String.IsNullOrEmpty(s.map))return;
            if(room!=s.room||s.frame-scan>=96){
                room=s.room;scan=s.frame;list=QueryAudit.Of<RescuableNpc>("Rescues");
            }
            if(list==null)return;
            foreach(var actor in list){
                if(actor==null||!actor.gameObject.activeInHierarchy)continue;
                var type=(NpcType)code.GetValue(actor);int mask=Flag(type);
                if(mask==0||(s.rescued&mask)!=0)continue;
                var cell=cage.GetValue(actor) as Cage;
                if(cell==null)continue;
                var trigger=cell.collider;
                var p=trigger!=null&&trigger.enabled?trigger.bounds.center:cell.transform.position;
                if(s.bounds!=null&&s.bounds.Length==4&&(p.x<s.bounds[0]-1||p.x>s.bounds[2]+1))continue;
                s.rescueNearby=mask;s.prisonX=p.x;s.prisonY=p.y;
                s.prisonActive=trigger!=null&&trigger.enabled&&trigger.gameObject.activeInHierarchy;
                return;
            }
        }
    }
    internal static partial class Pilot {
        static int rescueStart=-1,rescueRoom=-1;
        static int releaseAt=-1,releaseRoom=-1,releaseBit=-1,releaseKey=0;
        static float pressSince=-20;
        static int ReleasePrompt(State s){
            if(s.blocked||s.dialogue||s.objectNames==null||s.rescued==15)return -1;
            for(int i=0;i<s.objectCount;i++){
                if(Usable(s,i)==0||!s.objectNames[i].StartsWith("PressInteractionInvoker/")||
                    !s.objectNames[i].EndsWith("/ReleaseInteraction")||s.prices[i]>0)continue;
                if(releaseRoom!=s.room||t<releaseAt){
                    releaseBit=s.rescued;releaseRoom=s.room;releaseAt=t;releaseKey=0;nav.Forget();
                }
                if(releaseBit!=s.rescued||t-releaseAt>4800)return -1;
                float dx=X(s,i),dy=Y(s,i);string hint=s.pressHints[i]??"";
                bool offered=Popup(s,i)||hint.IndexOf("|True|True|",StringComparison.Ordinal)>=0;
                if(!offered && (Math.Abs(dx-s.footX)>.47f||Math.Abs(dy-s.footY)>1.32f)){
                    releaseKey=0;int movement=nav.Go(s,dx,dy,true);
                    Why="approach release prompt "+nav.note;return movement;
                }
                if(!offered || String.IsNullOrEmpty(hint)){
                    // The prompt exists as soon as a rescue wave finishes. Its
                    // button is enabled only after the enclosing object breaks.
                    releaseKey=0;float offset=dx-s.footX;
                    if(Math.Abs(offset)>1.06f){Why="reach trapped ally";return Dir(offset);}
                    int face=Dir(offset,.07f);
                    if(face!=0&&face!=(s.facing>0?R:L)){Why="orient for cage";return face;}
                    s.policyAction=Why="break barrier for release";
                    return Pulse(Attack,6);
                }
                int press=s.pressKeys[i];
                if(press==0)press=Use;
                if(press!=releaseKey){releaseKey=press;pressSince=Time.realtimeSinceStartup;Why="read release prompt";return 0;}
                float elapsed=Time.realtimeSinceStartup-pressSince;
                if(elapsed>1.45f){releaseKey=0;Why="recheck release";return 0;}
                s.policyAction=Why="hold release "+press+" "+hint;
                return elapsed<.055f?0:press;
            }
            return -1;
        }
        static int Liberate(State s){
            if(s.rescueNearby==0||!s.prisonActive||s.blocked||s.dialogue)return -1;
            if(rescueRoom!=s.room||rescueStart<0||t<rescueStart){
                rescueRoom=s.room;rescueStart=t;nav.Forget();
            }
            // Stop a failed interaction from monopolising the run.
            if(t-rescueStart>1850)return -1;
            float dx=s.prisonX-s.footX,dy=s.prisonY-s.footY;
            int dir=Dir(dx,.04f);
            if(Math.Abs(dx)>1.18f||dy<-.75f||dy>s.bodyHeight+1.06f){
                int key=nav.Go(s,s.prisonX,s.prisonY,true);Why="rescue approach "+nav.note;
                return key;
            }
            if(!s.grounded&&s.vy<0&&Math.Abs(dx)>.8f)return dir;
            if(dir!=0&&dir!=(s.facing>0?R:L)&&Math.Abs(dx)>.12f){Why="face cage";return dir;}
            s.policyAction=Why="rescue trapped ally";
            return Pulse(Attack,6);
        }
    }
}
