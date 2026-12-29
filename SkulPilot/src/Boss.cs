using System;
using System.Collections.Generic;
using UnityEngine;
using HarmonyLib;
using U=UnityEngine.Object;

namespace SkulGym {
    public sealed partial class State {
        public float[] fists;
        public string[] attackNames;
    }
    // Read moving hand colliders, not the boss's next move or RNG.
    internal static class Hands {
        class Mark {
            internal Collider2D hit;
            internal MonoBehaviour actor;
            internal object detector;
            internal bool sweep;
            internal float x,y;
            internal int frame=-999;
        }
        static Type slam=AccessTools.TypeByName("Characters.AI.YggdrasillElderEnt.SlamHand");
        static Type sweep=AccessTools.TypeByName("Characters.AI.YggdrasillElderEnt.SweepHand");
        static Type sensor=AccessTools.TypeByName("Characters.AI.YggdrasillElderEnt.YggdrasillElderEntCollisionDetector");
        static System.Reflection.FieldInfo on=sensor==null?null:AccessTools.Field(sensor,"_running");
        static Dictionary<int,Mark> list=new Dictionary<int,Mark>();
        static int last=-500,room;
        static void Scan(Type kind){
            if(kind==null)return;
            foreach(var raw in QueryAudit.Of(kind,"Boss")){
                var view=raw as MonoBehaviour;
                if(view==null||list.ContainsKey(raw.GetInstanceID()))continue;
                var col=AccessTools.Field(kind,"_collider").GetValue(raw) as Collider2D;
                var detector=AccessTools.Field(kind,"_collisionDetector").GetValue(raw);
                if(col!=null)list[raw.GetInstanceID()]=new Mark {actor=view,hit=col,detector=detector,sweep=kind==sweep};
            }
        }
        public static void Read(State s){
            if(s.room!=room||s.frame<last){list.Clear();last=-100;room=s.room;}
            if(s.frame-last>=10){Scan(slam);Scan(sweep);last=s.frame;}
            var boxes=new List<float>();var labels=new List<string>();
            var observed=ThreatTrace.Active?new List<int>():null;
            foreach(var m in list.Values){
                if(!m.actor||!m.actor.isActiveAndEnabled||!m.hit)continue;
                var b=m.hit.bounds;
                if(b.size.x<.01f){
                    var box=m.hit as BoxCollider2D;var ball=m.hit as CircleCollider2D;
                    var size=box?box.size:ball?Vector2.one*ball.radius*2:Vector2.one*2;
                    var dx=m.hit.transform.TransformVector(size.x,0,0);var dy=m.hit.transform.TransformVector(0,size.y,0);
                    b=new Bounds(m.hit.transform.TransformPoint(m.hit.offset),new Vector3(Math.Abs(dx.x)+Math.Abs(dy.x),Math.Abs(dx.y)+Math.Abs(dy.y),0));
                }
                float x=b.center.x,y=b.center.y,dt=Math.Max(1,s.frame-m.frame);
                float vx=(x-m.x)/dt,vy=(y-m.y)/dt;
                if(dt>5 || Math.Abs(vx)>4||Math.Abs(vy)>4)vx=vy=0;
                bool running=on!=null&&m.detector!=null&&(bool)on.GetValue(m.detector);
                boxes.AddRange(new[]{b.min.x,b.min.y,b.max.x,b.max.y,vx,vy,running?1f:0f});
                labels.Add(m.sweep?"sweep":"slam");
                if(observed!=null)observed.Add(m.actor.GetInstanceID());
                m.frame=s.frame;m.x=x;m.y=y;
            }
            s.fists=boxes.ToArray();s.attackNames=labels.ToArray();
            if(observed!=null)s.observedBoxes=observed.ToArray();
        }
    }
    internal static partial class Pilot {
        static int lastTree;
        static float lastTreeX,lastTreeY;
        static bool TreeRisk(State s,int i,out int side){
            float px=s.footX,py=s.footY,w=s.halfWidth,h=s.bodyHeight;
            float ax=BodyX(s,i),ay=BodyY(s,i),pivot=EX(s,i);
            float vx=ax-lastTreeX,vy=ay-lastTreeY;
            if(t-lastTree!=1){vx=vy=0;}
            lastTree=t;lastTreeX=ax;lastTreeY=ay;
            var fs=s.fists;
            side=px>pivot?L:R;
            if(s.evasion||s.invulnerability)return false;
            if(fs!=null)for(int j=0;j+6<fs.Length;j+=7){
                float u=fs[j+4],v=fs[j+5];
                if(fs[j+6]==0&&v>-.13f&&Math.Abs(u)<.18f)continue;
                if(v>.12f&&Math.Abs(u)<.04f)continue;
                for(int k=Components.Clock?1:0;k<=(Components.Clock?6:0);k++){
                    if(fs[j]+k*u>px+w+.14f||fs[j+2]+k*u<px-w-.14f||fs[j+1]+k*v>py+h+.08f||fs[j+3]+k*v<py-.22f)continue;
                    if(Math.Abs(u)>.07f)side=u>0?L:R;
                    else side=px<.5f*(fs[j]+fs[j+2])?L:R;
                    return true;
                }
            }
            if(!Components.Clock)return false;
            float width=s.enemyBoxes[i*4+2]-s.enemyBoxes[i*4];
            float offset=ax-pivot;
            if(Math.Abs(offset)<.85f&&vy<-.11f&&ay-py<1.85f&&width<4.1f&&Math.Abs(px-ax)<3.28f)return true;
            if(offset*vx<0 && Math.Abs(vx)>.056f&&width>3.72f&&ay>py+.85f){
                float delta=(ax-pivot-.33f*(px-pivot))*-Math.Sign(vx);
                if(delta>-.28f&&delta<(vx<0?1.67f:2.22f)){side=vx>0?L:R;return true;}
            }
            return false;
        }
        static int Tree(State s,int i,int dir,float dx,float dy,float gap,bool danger,float source){
            int side;
            bool impact=TreeRisk(s,i,out side)&&Components.Dodge;
            ThreatTrace.Moving(s,impact,danger,lastDodge,t);
            if(danger&&!impact)side=source>0?R:L;
            if(s.evasion||s.actionType=="Dash"&&t-lastDodge<=13){Why="tree safe";return 0;}
            if((danger||impact)&&t-lastDodge>13&&!s.invulnerability){
                if(s.dashReady){lastDodge=t;Why=impact?"tree hand":"tree projectile";return Dash|side;}
                if(s.swapReady&&t-lastSwap>=30){lastSwap=t;Why="tree shelter";return Swap|side;}
                if(s.grounded&&t-lastJump>=20){lastJump=t;Why="tree leap";return Jump|side;}
            }
            bool attack=s.actionType=="JumpAttack" || s.actionType=="BasicAttack" || s.actionType=="Skill";
            int toward=Dir(EX(s,i)-s.footX,.65f);
            if(Math.Abs(s.footX-EX(s,i))>4.65f){
                Why="return below head";return toward;
            }
            if(!Has(s.essence,"Slime")&&s.hasEssence&&s.essenceCd<=.001f&&t-lastCall>25&&dy<2.4f&&CommitEssence(s)){lastCall=t;Why="tree quint";return Ess|dir;}
            int sw=ConsiderSwitch(s,gap<1.5f&&dy<2f,gap,impact);
            if(sw!=0&&dy<2.45f&&t-lastCast>=14){lastSwap=t;Why="tree swap";return sw|dir;}
            if(attack&&s.motionTime<.66f&&s.actionType=="Skill"&&t-lastCast<58){Why="tree cast hold";return 0;}
            if(Math.Abs(dx)>.25f&&dir!=(s.facing>0?R:L)&&!attack){Why="tree turn";return dir;}
            if(gap<1.48f&&dy<1.72f&&t-lastCast>15&&(!attack||s.motionTime>.65f)){
                int k=s.skill1Ready?SkillA:s.skill2Ready&&s.skull!="Skul"?SkillB:0;
                if(k!=0){lastCast=t;Why="tree skill";return k;}
            }
            if(gap<1.32f&&dy<1.18f&&dy+s.enemies[13*i+9]>.10f&&t-lastSwing>4){
                lastSwing=t;Why="tree strike";return Attack;
            }
            if(s.grounded&&dy>1.13f&&t-lastJump>10){
                lastJump=t;Why="tree rise";return Jump|toward;
            }
            if(!s.grounded&&s.airJumpCount==0&&s.vy<2.8f&&s.vy> -11f&&dy>.74f&&t-lastJump>=12&&!attack){
                lastJump=t;Why="tree second rise";return Jump|toward;
            }
            Why="track tree";return toward;
        }
    }
}
