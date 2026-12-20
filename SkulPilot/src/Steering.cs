using System;
using System.Collections.Generic;
namespace SkulGym {
    public sealed partial class State {
        public int dodgeLead,steerRequests,steerSuccess,dashSamples;
        public float expectedTravel;
    }
    internal static partial class Pilot {
        // A dash often travels in the facing direction from the previous tick.
        // Estimate travel distance and immunity duration from executed commands.
        sealed class DashDynamics {
            struct Sample { public int n;public float distance,span; }
            readonly Dictionary<string,Sample> byHead=new Dictionary<string,Sample>();
            int waitUntil=-1,want,began=-100,launch=0,last=0,room=-1;
            float x;
            bool observed;
            string head="";
            public int requests,completed,samples;
            public void Reset(){
                requests=completed=samples=0;byHead.Clear();
                waitUntil=-1;began=-100;observed=false;room=-1;want=0;
            }
            public void Observe(State s){
                if(s.room!=room||s.blocked||s.dialogue||s.frame<=last){
                    waitUntil=-1;began=-100;room=s.room;observed=false;
                }
                last=s.frame;
                int age=s.frame-began;
                if(age<1||age>44||s.skull!=head)return;
                if(s.evasion||s.invulnerability&&s.actionType=="Dash"){
                    observed=true;return;
                }
                if(!observed||age<5)return;
                observed=false;
                float signed=launch*(s.footX-x);
                if(signed<1||signed>8||s.wallLeft||s.wallRight||age>=39)return;
                Sample a;byHead.TryGetValue(head,out a);
                float rate=1f/Math.Min(++a.n,30);
                a.distance+=(signed-a.distance)*rate;
                a.span+=(age-1-a.span)*rate;
                byHead[head]=a;samples++;
            }
            public float Reach(State s){
                Sample a;byHead.TryGetValue(s.skull??"",out a);
                return ((s.category=="Power"?3.45f:2.82f)*5+a.distance*a.n)/(a.n+5);
            }
            public int Duration(State s){
                Sample a;byHead.TryGetValue(s.skull??"",out a);
                return (int)Math.Round(((s.category=="Power"?18:13)*6+a.span*a.n)/(a.n+6));
            }
            static float Cost(State s,int side,float reach,int actor,float align){
                int d=side==L?-1:1;
                float px=s.footX+d*reach,py=s.footY;
                if(s.wallRight&&d>0||s.wallLeft&&d<0)px=s.footX;
                float ex=BodyX(s,actor),ey=BodyY(s,actor);
                float relation=Math.Abs(ex-px);
                // Landing a few steps from support can consume an entire damage window.
                float best=12;
                foreach(var f in nav.floors){
                    if(f.y>py+.35f||f.harm)continue;
                    float gap=f.Gap(px);
                    if(gap>1.4f)continue;
                    float down=Math.Max(0,py-f.y);
                    float missed=ey>py-.8f?down:Math.Max(0,ey-f.y);
                    float v=gap*3.2f+Math.Min(9,missed*1.15f)+Math.Min(3,.20f*down);
                    if(v<best)best=v;
                }
                if(Math.Abs(s.footY-ey)>3.4f)best*=.77f;
                float order=align==side?0:1.15f;
                return best+Math.Min(9f,.56f*relation)+order;
            }
            int Direction(State s,int initial){
                if(lastAim==0 || s.enemyCount==0)return initial;
                int i=Array.IndexOf(s.enemyIds,lastAim);
                if(i<0||(s.enemies[13*i+7]!=3&&s.enemies[13*i+7]!=2))return initial;
                float d=Reach(s);s.expectedTravel=d;
                float left=Cost(s,L,d,i,initial),right=Cost(s,R,d,i,initial);
                return left<right?L:R;
            }
            int Begin(State s,int side){
                x=s.footX;head=s.skull;launch=s.facing>0?1:-1;
                began=s.frame;observed=false;return side|Dash;
            }
            public int Instant(State s,int keys){return (keys&Dash)!=0?Begin(s,keys&3):keys;}
            public int Resolve(State s,int keys){
                if(s.frame<=waitUntil){
                    waitUntil=-1;
                    if(s.dashReady&&!s.invulnerability&&!s.evasion&&s.enemyCount>0&&!s.blocked&&!s.dialogue){
                        if((s.facing>0?R:L)==want)completed++;
                        lastDodge=t;s.policyAction=Why="dash after steering";return Begin(s,want);
                    }
                }
                if((keys&Dash)==0 || s.blocked || s.dialogue || s.evasion || !s.dashReady)return keys;
                int side=keys&(L|R);
                if(side==0)return Begin(s,side);
                if(t!=lastDodge||s.enemyCount==0||s.invulnerability)return Begin(s,side);
                float lead=s.dodgeLead;
                if(Why=="anticipate impact")lead=s.impactOffset;
                if(Why=="evade learned rhythm")lead=s.rhythmLead;
                // Never defer a point-blank dodge to turn. Only change heading in
                // a wind-up with time to observe whether the turn actually worked.
                if(lead>=3.5f&&s.actionType!="Skill"&&s.actionType!="JumpAttack"&&s.actionType!="Swap"){
                    if(s.predictedLoss<=0)side=Direction(s,side);
                    if(side!=(s.facing>0?R:L)){
                        float origin,eta;
                        if(!Danger(s,out origin,out eta)||eta>=3){
                            want=side;waitUntil=t+1;requests++;s.policyAction=Why="steer before dash";return side;
                        }
                    }
                }
                return Begin(s,side);
            }
        }
        static readonly DashDynamics steering=new DashDynamics();
    }
}
