using System;
using System.Collections.Generic;

namespace SkulGym {
    public sealed partial class State {
        public int forecastDelay,conservedActions,observedLocks,threatFrom;
        public float windowConfidence,predictedLock;
    }
    internal static partial class Pilot {
        // Learn the non-cancellable part of each attack from actual dash availability.
        // Skill identity and observed posture matter, controller button number alone is insufficient.
        sealed class Interruptions {
            struct Lag {public int samples; public float mean;}
            readonly Dictionary<string,Lag> ledger=new Dictionary<string,Lag>();
            string candidate="";int start,room=-1;bool locked;
            public int conserved,count;
            public void Reset(){candidate="";ledger.Clear();room=-1;conserved=count=0;}
            public void Observe(State s){
                if(s.room!=room||s.blocked||s.dialogue){candidate="";room=s.room;}
                if(candidate=="")return;
                int age=s.frame-start;
                if(s.dashCd>.02f||s.evasion||s.frame<start||age>=150){candidate="";return;}
                if(!s.dashReady){locked=true;return;}
                if(!locked && age<5)return;
                Lag q;ledger.TryGetValue(candidate,out q);
                q.mean+=((locked?age:0)-q.mean)/Math.Min(14,++q.samples);
                ledger[candidate]=q;count++;candidate="";
            }
            static string Id(State s,int key){
                if((key&Swap)!=0)return "swap/"+s.nextSkull;
                if((key&SkillA)!=0)return "skill/"+s.skill1;
                if((key&SkillB)!=0)return "skill/"+s.skill2;
                return (s.grounded?"basic/":"air/")+s.skull;
            }
            float Cost(State s,int key){
                Lag row;
                ledger.TryGetValue(Id(s,key),out row);
                float prior=(key&Swap)!=0?35:(key&(SkillA|SkillB))!=0?44:s.grounded?6:32;
                if((key&(SkillA|SkillB))!=0)prior=skills.Lag((key&SkillA)!=0?s.skill1:s.skill2,prior);
                return (row.mean*row.samples+prior*3)/(row.samples+3);
            }
            public int Pick(State s,int key){
                if(s.blocked||s.dialogue||s.enemyCount==0||!s.dashReady||s.evasion||s.invulnerability||
                    (key&(Jump|Dash|Use|Down|Cancel|OK))!=0 || (key&(Attack|SkillA|SkillB|Swap))==0)return key;
                float lockTime=Cost(s,key);s.predictedLock=lockTime;
                if(s.forecastDelay>0 && s.forecastDelay<=lockTime+2 && s.windowConfidence>.55f && s.frame-idle<420){
                    // Keep moving during the windup, or use a short basic if it will finish in time.
                    int i=Array.IndexOf(s.enemyIds,s.threatFrom);
                    float dx=i<0?0:BodyX(s,i)-s.footX;
                    bool close=i>=0 && Math.Abs(dx)<2.25f+s.enemies[13*i+8]*.5f;
                    bool forward=dx==0||dx>0==s.facing>0;
                    bool quick=s.grounded && close && forward && Cost(s,Attack)+4<s.forecastDelay && (priorKey&Attack)==0;
                    if(s.shield<18||lockTime>35){
                        conserved++;s.policyAction=Why=quick?"short attack window":"reserve dash";
                        if(quick)key=Attack;
                        else if(i>=0&&!close&&Math.Abs(dx)>3.1f)key=Dir(dx);
                        else if(i>=0&&close&&s.grounded&&s.forecastDelay>11)key=s.wallRight?L:s.wallLeft?R:dx>0?L:R;
                        else key=0;
                    }
                }
                if((key&(Swap|Attack|SkillA|SkillB))!=0 && candidate==""){
                    candidate=Id(s,key);start=s.frame;room=s.room;locked=false;
                }
                return key;
            }
        }
        static readonly Interruptions recovery=new Interruptions();
    }
}
