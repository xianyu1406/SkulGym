using System;
namespace SkulGym {
    // The candidate veto concerns only a neural addition to the original
    // controller. It has no authority to remove an existing physics decision.
    // All execution feedback comes from the current episode and from inputs
    // BEFORE the current one. The shadow price is logged in both treatments.
    internal static class GuardPrice {
        static float tension,impact,previous,attempts,answers;
        static int room,seen,issued;
        internal static float Strike{get{return impact;}}
        internal static float Credit{get{return (8+answers)/(10+attempts);}}
        internal static void Reset(){seen=room=issued=-20;previous=attempts=answers=0;tension=.018f;impact=10;}
        internal static void See(State s){
            if(seen>=s.frame)Reset();
            if(room!=s.room||s.blocked||s.dialogue)issued=-20;
            else{
                if(issued>=0){
                    if(s.frame-issued<=5 && (s.evasion||s.actionType=="Dash")){
                        answers++;attempts++;issued=-20;
                    }else if(s.frame-issued>5){attempts++;issued=-20;}
                    if(attempts>=80){attempts*=.75f;answers*=.75f;}
                }
                if(s.hp>0&&s.enemyCount>0&&!s.cleared&&s.frame==seen+1){
                    float harm=Math.Min(70,Math.Max(0,s.taken-previous));
                    if(harm>.5f)impact+=.10f*(harm-impact);
                    tension+=(harm-tension)/1200f;
                }
            }
            seen=s.frame;room=s.room;previous=s.taken;
        }
        internal static void Issue(State s,int key){
            if((key&32)!=0&&s.dashReady&&!s.evasion&&!s.invulnerability&&!s.blocked&&!s.dialogue)issued=s.frame;
        }
        internal static float Unit(float val){return Math.Max(0,Math.Min(1,val));}
        // All terms are in HP equivalents. The price of disengagement grows
        // with measured damage per tick, reachable attack time and reserves.
        internal static bool Keep(float cause,float end,float severity,float barrier,float ready,
                 float rate,int span,float reserve,bool opportunity,bool swap,out float gain,out float cost){
            float exposure=Unit(cause-.35f*Unit(end));
            gain=exposure*Unit(ready)*Math.Max(0,severity-Math.Max(0,barrier));
            float elapsed=Math.Max(4,Math.Min(35,span))*(swap?1.15f:1);
            float burn=Math.Max(.006f,Math.Min(.10f,rate));
            float time=opportunity?1.65f:.42f;
            cost=2.0f*elapsed*burn*time*(.32f+1.15f*Unit(reserve));
            if(float.IsNaN(gain)||float.IsNaN(cost))return true;
            return gain>=cost;
        }
        internal static bool Admit(State s,float cause,float landing,bool opportunity,int proposal){
            float gain,cost;
            float reserve=Unit((s.hp+s.shield)/Math.Max(1,s.maxHp)+.55f*Pilot.StudySpare(s));
            bool swap=(proposal&512)!=0;
            bool justified=Keep(cause,landing,impact,s.shield,swap?.68f:Credit,tension,Pilot.DodgeSpan(s),
                               reserve,opportunity,swap,out gain,out cost);
            // Confirmed urgent physical cues take precedence even when the
            // single-contact utility surrogate is unreliable.
            bool accept=justified || (s.expectedStrike>.45f&&s.impactOffset>0&&s.impactOffset<=4)||
                (s.predictedLoss>0&&s.dodgeLead<=3) || (s.forecastDelay>0&&s.forecastDelay<=3) ||
                s.hp<=impact*1.25f;
            DecisionStudy.Price(gain,cost,!accept,Math.Min(impact,s.shield),tension);
            return !DecisionStudy.gate||accept;
        }
    }
    internal static partial class Pilot {internal static float StudySpare(State s){return SpareLife(s);}}
}
