using System;
using System.Collections.Generic;
using Characters;
using UnityEngine;
using HarmonyLib;
namespace SkulGym {
    public sealed partial class State {
        public float[] supportBoxes;
        public int[] supportKinds;
    }
    // Project physical landing surfaces attached to active opponents.
    // Do not read their state machines or future action choices.
    internal static class Supports {
        static readonly Dictionary<int,Collider2D> plate=new Dictionary<int,Collider2D>();
        static readonly Dictionary<Type,System.Reflection.FieldInfo> fields=new Dictionary<Type,System.Reflection.FieldInfo>();
        static int room=-1;
        public static void Observe(State s, Character[] foes){
            if(room!=s.room || s.frame==0){plate.Clear();room=s.room;}
            s.supportKinds=new int[foes.Length];s.supportBoxes=new float[foes.Length*4];
            s.enemyShields=new float[foes.Length];
            for(int i=0;i<foes.Length;i++){
                var c=foes[i];
                if(c.health.shield!=null)s.enemyShields[i]=(float)c.health.shield.amount;
                Collider2D b;int id=c.GetInstanceID();
                if(!plate.TryGetValue(id,out b)){
                    var controller=c.GetComponentInChildren<Characters.AI.AIController>();
                    if(controller==null)controller=c.GetComponentInParent<Characters.AI.AIController>();
                    if(controller!=null){
                        Type ty=controller.GetType();
                        System.Reflection.FieldInfo f;
                        if(!fields.TryGetValue(ty,out f)){
                            f=ty.GetField("_platformCollider",System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.Public|System.Reflection.BindingFlags.NonPublic);
                            fields.Add(ty,f);
                        }
                        if(f!=null)b=f.GetValue(controller) as Collider2D;
                    }
                    // Several actor prefabs expose the step sensor directly as a
                    // trigger, with no separate AIController component.
                    if(b==null)foreach(var zone in c.GetComponentsInChildren<Collider2D>(true)){
                        if(zone==null||!zone.isTrigger||zone.name!="PlatformTrigger")continue;
                        b=zone;break;
                    }
                    plate[id]=b;
                }
                if(b==null)continue;
                s.supportKinds[i]=1;
                if(!b.enabled || !b.gameObject.activeInHierarchy)continue;
                s.supportKinds[i]=2;
                var bounds=b.bounds;int j=i*4;
                s.supportBoxes[j]=bounds.min.x;s.supportBoxes[j+1]=bounds.min.y;
                s.supportBoxes[j+2]=bounds.max.x;s.supportBoxes[j+3]=bounds.max.y;
            }
        }
    }
    internal static partial class Pilot {
        static int liftId,startedLeap,wakeAt;
        static float beforeStep,stepHp;
        static int risingAt,risingActor,jumpCount,jumpBlocked;
        static float risingLife;
        static int FromBelow(State s,int i,float dx,float dy){
            // A target standing on a one-way platform may be hittable even if the feet
            // cannot land on it. Test an attack at the apex before routing via distant ledges.
            int id=s.enemyIds[i];
            if(s.grounded){
                if(risingActor!=0){
                    if(t-risingAt<6){Why="release vertical action";return Dir(dx,.24f);}
                    if(s.damage>risingLife+.1f)jumpCount=0;
                    else if(++jumpCount>=3){jumpBlocked=t+680;jumpCount=0;}
                    risingActor=0;
                }
                if(t<jumpBlocked||dy<4.78f||dy>4.77f+s.bodyHeight+.38f||Math.Abs(dx)>7||t-idle<100)return -1;
                var land=nav.Here(BodyX(s,i),BodyY(s,i),.36f);
                var here=nav.Here(s.footX,s.footY,.36f);
                if(land==null||!land.thin||here==null||here.Gap(BodyX(s,i))>.12f||here.harm)return -1;
                int step=Dir(dx,.26f);
                if(Math.Abs(dx)>1.45f){Why="approach from below";return step;}
                if((priorKey&Jump)!=0){Why="prepare vertical attack";return step;}
                risingActor=id;risingAt=t;risingLife=s.damage;lastJump=t;nav.Forget();
                Why="start vertical attack";return step|Jump;
            }
            if(risingActor!=id||t-risingAt>65||t-risingAt<0||s.ceiling||Math.Abs(dx)>3f)return -1;
            int dir=Dir(dx,.18f);
            if(t-risingAt>=18 && s.airJumpCount==0 && s.vy<2 && t-lastJump>10){
                lastJump=t;Why="extend vertical attack";return dir|Jump;
            }
            if(s.airJumpCount>0 && dy<=s.bodyHeight+.64f && s.vy<8 && t-lastSwing>4 && (priorKey&Attack)==0){
                lastSwing=t;Why="attack through floor";return dir|Attack;
            }
            Why="vertical approach";return dir;
        }
        static int TryStep(State s,int i,float dx,float dy){
            int id=s.enemyIds[i];
            bool platform=s.supportKinds!=null && s.supportKinds[i]==2;
            if(liftId==id && t-wakeAt<135)return -1;
            // A tall sprite alone is not a traversable surface. A failed attack
            // may simply be on cooldown. Require the observed, enabled platform.
            bool test=platform && t-hitAt>15;
            if(!platform){if(liftId==id)liftId=0;return -1;}
            if(liftId!=id||t-startedLeap>100||t<startedLeap){
                if(!test || Math.Abs(dx)>4.8f || dy>2 || dy< -1.58f ||!s.grounded)return -1;
                liftId=id;startedLeap=t;beforeStep=s.footY;stepHp=s.enemies[13*i+4];
            }
            int dt=t-startedLeap;
            if(s.vy>18 || s.grounded && dt>15 && s.footY>beforeStep+1.1f || s.enemies[13*i+4]<stepHp-.1f){
                wakeAt=t;startedLeap=t-103;return -1;
            }
            float targetX=.5f*(s.supportBoxes[4*i]+s.supportBoxes[4*i+2]);
            int side=Dir(targetX-s.footX,.12f);
            Why="step on moving surface";
            if(dt==0){lastJump=t;return Jump|side;}
            if(s.grounded&&dt>12){startedLeap=t-102;wakeAt=t-80;return -1;}
            if(!s.grounded&&s.airJumpCount==0&&s.vy<=1.95f&&dt>=15&&!s.ceiling&&t-lastJump>=9){
                lastJump=t;return Jump|side;
            }
            return side;
        }
    }
}
