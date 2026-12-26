using System;
using System.Collections.Generic;
using UnityEngine;
using Level;
using U=UnityEngine.Object;

namespace SkulGym {
    public sealed partial class State {
        public float[] breakables;public int[] breakableIds;public string[] interactionModes; public int[] pressKeys;public string[] pressHints;
    }
    internal static class ObstacleScan {
        static readonly System.Reflection.FieldInfo released=HarmonyLib.AccessTools.Field(typeof(Runnables.PressInteractionInvoker),"_releaseButton");
        static readonly System.Reflection.FieldInfo action=HarmonyLib.AccessTools.Field(typeof(UI.PressingButton),"_action");
        static readonly System.Reflection.FieldInfo auto=HarmonyLib.AccessTools.Field(typeof(UI.PressingButton),"_detectPressingSelf");
        static int room=-1,check=-1;
        public static void Prompt(State s,int i,InteractiveObject o){
            var b=released.GetValue(o) as UI.PressingButton;
            if(!b)return;
            var p=action.GetValue(b) as InControl.PlayerAction;
            if(p==null)return;
            int idx=Bridge.Index(p);
            s.pressKeys[i]=idx<0?0:1<<idx;
            s.pressHints[i]=p.Name+"|"+b.isActiveAndEnabled+"|"+auto.GetValue(b)+"|"+p.IsPressed;
        }
        static DestructibleObject[] seen;
        public static void Observe(State s){
            if(s.frame<check||s.frame-check>48 || s.room!=room||seen==null){
                seen=QueryAudit.Of<DestructibleObject>("Explore");
                check=s.frame;room=s.room;
            }
            List<float> boxes=new List<float>();List<int> ids=new List<int>();
            foreach(var o in seen){
                if(!o||!o.isActiveAndEnabled||o.destroyed)continue;
                var c=o.collider;
                if(!c || !c.enabled || !c.gameObject.activeInHierarchy)continue;
                var b=c.bounds;
                if(b.size.x<.05f || b.size.y<.05f)continue;
                ids.Add(o.GetInstanceID());
                boxes.AddRange(new[]{b.min.x,b.min.y,b.max.x,b.max.y});
                if(ids.Count>=80)break;
            }
            s.breakables=boxes.ToArray();s.breakableIds=ids.ToArray();
        }
    }
    internal static partial class Pilot {
        static int inspectId,inspectAt,lockedSince=-1,contactSince=-1; static float inspectBest;
        static bool ExitOnMap(State s,int i){
            if(s.objects[6*i+5]==0)return false;
            if(s.bounds==null||s.bounds.Length!=4)return true;
            float x=X(s,i),y=Y(s,i);
            return x>=s.bounds[0]-1.5f&&x<=s.bounds[2]+1.5f&&y>s.bounds[1]+.1f&&y<=s.bounds[3]+3f;
        }
        static int seekRoom=-1,seekPhase,seekAt;
        static int TraverseUnknown(State s){
            if(!s.cleared||s.combat||s.bounds==null||s.bounds.Length!=4||t-idle<120)return -1;
            float center=0;int n=0;
            for(int i=0;i<s.objectCount;i++){
                if(s.objects[i*6+5]==0)continue;
                if(ExitOnMap(s,i))return -1;
                float x=X(s,i),y=Y(s,i);
                if(x<s.bounds[0]||x>s.bounds[2]||y<=s.bounds[3]+3)continue;
                center+=x;n++;
            }
            if(n==0)return -1;
            center/=n;
            if(seekRoom!=s.room||seekAt>t){seekRoom=s.room;seekPhase=0;seekAt=t;}
            float point=seekPhase%3==0?center:seekPhase%3==1?s.bounds[0]+1:s.bounds[2]-1;
            Walk.Floor floor=null;float best=float.MaxValue;
            foreach(var p in nav.floors){
                if(p.harm||p.pad || p.y<s.bounds[1]+.6f)continue;
                float cost=p.Gap(point)+.27f*Math.Abs(p.y-s.footY);
                if(cost<best){best=cost;floor=p;}
            }
            if(floor==null)return -1;
            point=floor.Clamp(point,.65f);
            if(Math.Abs(s.footX-point)<.56f||t-seekAt>1280){
                seekPhase++;seekAt=t;nav.Forget();
            }
            int keys=nav.Go(s,point,floor.y);
            Why="visit unopened gate region "+nav.note;return keys;
        }
        static int ApproachBoundary(State s){
            // Some battlefields release the next part of the room only at the current edge.
            // Use the actual directions of the registered exits, including when a map scrolls left.
            if(s.bounds==null||s.bounds.Length!=4||s.enemyCount>0&&!s.cleared)return -1;
            int dir=0;
            for(int j=0;j<s.objectCount;j++){
                if(s.objects[j*6+5]==0)continue;
                if(ExitOnMap(s,j))return -1;
                float x=X(s,j),y=Y(s,j);
                if(y<s.bounds[1] || y>s.bounds[3]+3f)continue;
                if(x<s.bounds[0]-1.5f)dir--;
                if(x>s.bounds[2]+1.5f)dir++;
            }
            if(dir==0)return -1;
            dir=BoundaryStudy.Select(s,dir);
            if(dir==0)return -1;
            float edge=dir<0?s.bounds[0]+.14f:s.bounds[2]-.14f;
            // A newly opened scrolling region may begin much higher than the
            // current position. Select an actual floor reaching that edge.
            Walk.Floor footing=null;
            float min=float.MaxValue;
            foreach(var floor in nav.floors){
                float gap=floor.Gap(edge);if(gap>.8f || floor.y>s.bounds[3]+.6f)continue;
                float travel=Math.Abs(floor.y-s.footY)+gap*5+(floor.harm?32:0);
                if(travel<min){min=travel;footing=floor;}
            }
            if(footing==null)footing=nav.Target(edge,s.footY);
            float goal=footing==null?s.footY:footing.y;
            int key=nav.Go(s,edge,goal,true);
            if(Math.Abs(s.footX-edge)<.4f && Math.Abs(goal-s.footY)<1f)key=dir<0?L:R;
            Why="advance boundary "+nav.note;return key;
        }
        static int SeekExit(State s){
            // Cleared encounters often present their reward only on approach to the exit.
            // Explore that region before attempting optional NPCs and props.
            int gate=-1;float dist=float.MaxValue;
            for(int j=0;j<s.objectCount;j++){
                if(!ExitOnMap(s,j))continue;
                float d=Math.Abs(X(s,j)-s.footX)+1.8f*Math.Abs(Y(s,j)-s.footY);
                if(d<dist){dist=d;gate=j;}
            }
            if(gate<0)return -1;
            if(lockedSince<0)lockedSince=t;
            if(dist<4.5f&&contactSince<0)contactSince=t;
            if(contactSince>=0&&t-contactSince>90 && (t-lockedSince)%1500>520||t-lockedSince>1250 && (t-lockedSince)%1500>720)return -1;
            int mv=nav.Go(s,X(s,gate),Y(s,gate));
            Why="seek exit "+nav.note;
            return mv;
        }
        static int obstacle,stuckDoor;
        static int FinishPassage(State s,int original){
            if(obstacle==0||!s.grounded||t-stuckDoor>110||s.dialogue||s.blocked||s.hp<=0||s.enemyIds==null||
                (original&(Use|OK|Cancel|SkillA|SkillB|Ess|Swap|Dash))!=0)return original;
            int j=Array.IndexOf(s.enemyIds,obstacle);if(j<0)return original;
            float dx=EX(s,j)-s.footX;
            if(Math.Abs(dx)>2.1f||Math.Abs(EY(s,j)-s.footY)>1.25f)return original;
            int clear=ClearPassage(s,s.footX+3*(dx<0?-1:1));return clear<0?original:clear;
        }
        static float durability;
        static int ClearPassage(State s,float goal){
            if(!s.grounded||Math.Abs(goal-s.footX)<1.6f)return -1;
            for(int j=0;j<s.enemyCount;j++){
                int k=j*13;
                if(s.enemies[k+7]!=5 || s.enemies[k+4]<1 || s.enemies[k+5]<5 || s.enemies[k+12]!=0)continue;
                float dx=EX(s,j)-s.footX,dy=EY(s,j)-s.footY;
                if(Math.Abs(dx)>2.2f || dx*(goal-s.footX)<-.06f || dy<-.8f || dy>s.bodyHeight+.5f)continue;
                if(s.enemyIds[j]!=obstacle||s.enemies[k+4]<durability-.1f){
                    obstacle=s.enemyIds[j];durability=s.enemies[k+4];stuckDoor=t;
                }
                if(t-stuckDoor>115)continue;
                int face=dx>0?R:L;
                if(Math.Abs(dx)>1.2f&&!(s.wallLeft||s.wallRight))return face;
                Why="test passage";
                if((s.facing>0)!=(face==R))return face;
                if(t-stuckDoor>34&&t-lastCast>30&&(s.skill1Ready||s.skill2Ready)&&!s.hasLooseHead){
                    lastCast=t;return s.skill1Ready?SkillA:SkillB;
                }
                return Pulse(Attack,5);
            }
            return -1;
        }
        static int Inspect(State s){
            // Link closed interactions to overlapping breakable geometry. Try the available
            // action, watch for a state change and move on if it has no effect.
            ObstacleScan.Observe(s);
            int id=0,objectIndex=-1;float tx=0,ty=0,cost=float.MaxValue;bool press=false;
            for(int j=0;j<s.objectCount;j++){
                string name=s.objectNames[j];
                if(Usable(s,j)==0 || !(name.StartsWith("InteractionInvoker/")||name.StartsWith("PressInteractionInvoker/")) ||
                   Any(name,"DLC Purchase Slot Machine Locked /Unknown/ /Portalto") || s.prices[j]>0)continue;
                int tries,until;attempts.TryGetValue(s.objectIds[j],out tries);
                if(tries>2||skip.TryGetValue(s.objectIds[j],out until)&&until>t)continue;
                float x=X(s,j),y=Y(s,j);
                float score=Math.Abs(x-s.footX)+1.5f*Math.Abs(y-s.footY)+tries*8;
                if(Popup(s,j))score-=100;
                if(score>=cost)continue;
                cost=score;id=s.objectIds[j];objectIndex=j;tx=x;ty=y;
                press=name.StartsWith("PressInteractionInvoker/")||s.interactionModes[j]=="Pressing";
            }
            if(objectIndex>=0&&Popup(s,objectIndex)){
                Why="inspect offered interaction";int key=DoUse();
                if(key!=0){
                    int tries;attempts.TryGetValue(id,out tries);attempts[id]=tries+1;
                    if(press && (s.pressKeys[objectIndex]==0 || s.pressKeys[objectIndex]==Use))heldUse=t+90;
                    waitLoot=t+(press?100:60);LogChoice(s,"inspect "+s.objectNames[objectIndex],true);
                }
                return key;
            }
            if(t-idle<260)return -1;
            float best=float.MaxValue,ox=tx,oy=ty;bool obstruction=false;
            if(objectIndex<0)return -1;
            for(int i=0;i<s.breakableIds.Length;i++){
                int k=i*4,until;var b=s.breakables;
                if(skip.TryGetValue(s.breakableIds[i],out until)&&until>t)continue;
                float x=(b[k]+b[k+2])*.5f,y=b[k+1];
                float distance=Math.Abs(s.footX-x)+1.8f*Math.Abs(s.footY-y);
                float near=Math.Max(0,Math.Max(b[k]-ox,ox-b[k+2]))+Math.Max(0,Math.Max(b[k+1]-oy,oy-b[k+3]));
                if(near>1.5f)continue;
                float score=distance+near*5;
                if(score>=best)continue;
                best=score;id=s.breakableIds[i];tx=x;ty=y;obstruction=true;
            }
            if(id==0)return -1;
            float dx=tx-s.footX,dy=ty-s.footY,dist=Math.Abs(dx)+1.5f*Math.Abs(dy);
            if(id!=inspectId||dist<inspectBest-.5f){inspectBest=dist;inspectId=id;inspectAt=t;}
            if(t-inspectAt>480){
                skip[id]=t+1000;inspectId=0;nav.Forget();return -1;
            }
            if(Math.Abs(dx)<1.08f && Math.Abs(dy)<1.87f && (obstruction||t-inspectAt>30)){
                int facing=Dir(dx,.15f);
                Why=obstruction?"clear obstacle":"probe interaction";
                if(facing!=0 && facing!=(s.facing>0?R:L))return facing;
                if(!obstruction&&t-inspectAt>170 && t-inspectAt<210)return (t-inspectAt<185)?L:R;
                return Pulse(Attack,6);
            }
            int mv=nav.Go(s,tx,ty,true);Why="inspect "+nav.note;return mv;
        }
    }
}
