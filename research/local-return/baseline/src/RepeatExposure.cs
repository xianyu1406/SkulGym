using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEngine;
namespace SkulGym {
    public sealed partial class State {
        public int repeatedContacts,repositions;
        public float recurrence,avoidableExposure;
    }
    internal static partial class Pilot {
        // Local evidence for periodically unsafe positions, including invisible
        // residual damage. We retain the last strike from each active source, not
        // a map- or enemy-specific script. Candidate exits are rechecked in play.
        sealed class ExposureMemory {
            sealed class Region {
                public int frame,interval,count,actor;public float x,y,damage,level;
            }
            readonly Dictionary<int,Region> last=new Dictionary<int,Region>();
            readonly Dictionary<int,float> grouped=new Dictionary<int,float>();
            Region current;
            float[] weights;int room,lastStep,committed,heading;
            public int repeats,moves;
            public void Begin(string path){
                weights=null;last.Clear();room=-1;current=null;moves=repeats=committed=0;lastStep=-100;
                if(String.IsNullOrEmpty(path))return;
                string file=Path.Combine(Path.GetDirectoryName(path),"recurrence.json");
                if(!File.Exists(file))return;
                var data=JsonUtility.FromJson<Residual>(File.ReadAllText(file));weights=data.coefficients;
                if(weights==null||weights.Length!=36)throw new InvalidDataException("Contact recurrence model");
            }
            static float B(bool value){return value?1:0;}
            static float U(float a){return Math.Min(1,a);}
            public void See(State s){
                if(weights==null)return;
                if(s.room!=room){last.Clear();room=s.room;current=null;committed=0;}
                if(current!=null&&(s.frame-current.frame>49||Math.Abs(s.footX-current.x)>2.25f||Math.Abs(s.footY-current.y)>2.55f))current=null;
                if(current!=null){s.recurrence=current.level;s.avoidableExposure=current.level*current.damage;}
                if(s.hits==null||s.hits.Length==0||s.enemyCount==0||s.blocked||s.hp<=0)return;
                grouped.Clear();var shots=new HashSet<int>();
                foreach(var msg in s.hits){
                    string[] parts=msg.Split('|');int id;float value;
                    if(parts.Length<6||!int.TryParse(parts[1],out id)||!float.TryParse(parts[5],NumberStyles.Float,CultureInfo.InvariantCulture,out value))continue;
                    float amount;grouped.TryGetValue(id,out amount);grouped[id]=amount+value;
                    if(Has(parts[3],"(Clone)"))shots.Add(id);else shots.Remove(id);
                }
                foreach(var group in grouped){
                    int id=group.Key;float d=group.Value;
                    int j=Array.IndexOf(s.enemyIds,id);if(j<0||d<1)continue;
                    int k=j*13;
                    float dx=Math.Abs(EX(s,j)-s.footX),dy=Math.Abs(EY(s,j)-s.footY);
                    Region prior;last.TryGetValue(id,out prior);int age=prior==null?999:s.frame-prior.frame;
                    bool close=age<85&&Math.Abs(prior.x-s.footX)<1.65f&&Math.Abs(prior.y-s.footY)<1.85f;
                    float drift=close?Math.Abs(prior.x-s.footX)+Math.Abs(prior.y-s.footY):10;
                    bool regular=close&&prior.interval>=6&&Math.Abs(age-prior.interval)<=3;
                    bool same=close&&Math.Abs(prior.damage-d)<=Math.Max(.5f,.13f*d);
                    int serial=close?prior.count+1:0;
                    if(close)repeats++;
                    bool sweep=false;
                    if(s.sweeps!=null)for(int i=0;i<s.sweeps.Length;i+=5)if((int)s.sweeps[i+4]==id && s.sweeps[i+2]>s.sweeps[i]){sweep=true;break;}
                    var x=new float[]{
                        1,U(d/26),U(d*9/Math.Max(1,s.maxHp)),U(dx/8),U(dy/4),
                        B(s.grounded),B(s.actionType=="BasicAttack"),B(s.actionType=="Skill"),B(s.dashReady),s.enemies[k+12],B(s.enemies[k+7]==3),B(s.projectileCount>0),
                        B(String.IsNullOrEmpty(s.enemyMotionClips[j])),B(shots.Contains(id)),B(sweep),U(s.shield/15),
                        B(age<=48),B(close),B(close&&age>=20&&age<=35),B(dx>3.5f&&dy<1.4f),
                        B(s.projectileCount==0&&!sweep),U(Math.Abs(s.vx)/8),U(Math.Abs(s.vy)/15),B(s.enemies[k+3]==0),
                        U(serial/4f),B(regular),Math.Max(0,1-drift/.6f),B(same),
                        B(drift<.35f&&age>=15&&age<=38),B(drift<.35f&&s.grounded),B(drift<.35f&&s.projectileCount==0),
                        B(drift<.4f&&same&&s.grounded),B(s.enemies[k+7]==3&&d>10),B(s.enemyTiming==null||s.enemyTiming[j*3+1]==0),
                        U(s.hp/Math.Max(1,s.maxHp)),U(s.maxHp/350)
                    };
                    float z=0;for(int l=0;l<x.Length;l++)z+=x[l]*weights[l];
                    float baseRisk=(float)(1/(1+Math.Exp(-z)));
                    // Rapid repeats at exactly the same location update the historical prior.
                    float observations=drift<.5f?Math.Min(3,serial):0;
                    float p=(4*baseRisk+observations)/(4+observations);
                    var e=new Region{actor=id,x=s.footX,y=s.footY,frame=s.frame,damage=d,level=p,count=serial,interval=close?age:0};
                    last[id]=e;
                    if(current==null||current.frame<s.frame-15||p*d>=s.avoidableExposure){
                        current=e;s.recurrence=p;s.avoidableExposure=p*d;
                    }
                }
            }
            float Cost(State s,Walk.Floor p,int d,float x,float ex){
                if((d==L?s.wallLeft:s.wallRight)||p.Gap(x)>.04f)return 100;
                float q=Math.Abs(x-ex);
                float goal=Has(s.skull,"Alchemist")?4:1.5f;
                float value=.32f*Math.Abs(q-goal)+(s.facing==(d==L?-1:1)?0:1);
                foreach(var row in last.Values){
                    if(s.frame-row.frame>=58||Math.Abs(s.footY-row.y)>2)continue;
                    value+=row.level*row.damage*Math.Max(0,1-Math.Abs(row.x-x)/2.55f);
                }
                if(s.sweeps!=null)for(int i=0;i<s.sweeps.Length;i+=5)
                    if(x>s.sweeps[i]-s.halfWidth && x<s.sweeps[i+2]+s.halfWidth && s.footY+s.bodyHeight>=s.sweeps[i+1]&&s.footY<=s.sweeps[i+3])value+=6;
                return value;
            }
            public int Exit(State s,int target){
                if(current==null||target<0||!s.grounded||s.invulnerability||s.evasion||s.blocked||s.dialogue||s.shield>12||s.expectedStrike>.55f)return -1;
                int age=s.frame-current.frame;
                if(age>32||age<2||Math.Abs(s.footX-current.x)>1.40f)return -1;
                float ex=BodyX(s,target);
                float gap=Math.Abs(ex-s.footX);
                if(s.frame<committed){Why="move off contact";return heading;}
                if(s.frame-lastStep<21 || age>=18&&Math.Abs(s.vx)>2)return -1;
                if(s.retaliationTime>0&&age<8&&s.hp>current.damage*1.5f)return -1;
                // The displaced attack time is costlier in close combat.
                float cost=gap>3?3.4f:6.6f;
                if(s.fleshLimit>0&&s.gray>0)cost+=2.5f;
                if(s.avoidableExposure<=cost||current.count<1&&s.avoidableExposure<10)return -1;
                var p=nav.Here(s.footX,s.footY,.37f);
                if(p==null||p.harm)return -1;
                float reach=steering.Reach(s);
                float left=Cost(s,p,L,s.footX-reach,ex),right=Cost(s,p,R,s.footX+reach,ex);
                if(Math.Min(left,right)>=Math.Min(14,s.avoidableExposure))return -1;
                int dir=left<right?L:R;
                if(s.dashReady&&t-lastDodge>=8){
                    if((s.facing>0?R:L)!=dir&&age<15){Why="orient for safe ground";return dir;}
                    if((s.facing>0?R:L)!=dir)return -1;
                    lastStep=t;lastDodge=t;moves++;current=null;
                    s.policyAction=Why="leave repeated contact";return dir|Dash;
                }
                if(gap>2.8f&&age<15){
                    lastStep=t;moves++;committed=s.frame+13;heading=dir;
                    s.policyAction=Why="walk off repeat";return dir;
                }
                return -1;
            }
        }
        static readonly ExposureMemory recentHits=new ExposureMemory();
    }
}
