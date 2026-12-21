using System;
using Characters;
using HarmonyLib;
namespace SkulGym {
    public sealed partial class State {
        public float retaliationTime,retaliationDamage;
        public int counters,refunds;
    }
    // The active recovery opportunity is part of the player's current buff state.
    // Watch its remaining time and the outcome; never add or trigger the buff directly.
    internal static class Retaliation {
        static readonly Type effect=AccessTools.Inner(typeof(Characters.Gear.Synergy.Inscriptions.Revenge),"RevengeAbility");
        static readonly Type instance=AccessTools.Inner(effect,"Instance");
        static readonly System.Reflection.PropertyInfo valid=AccessTools.Property(effect,"recoverable");
        public static void Read(State s,Character p){
            var list=p.ability;if(list==null)return;
            for(int i=0;i<list.Count;i++){
                var active=list[i];
                if(active==null||active.GetType()!=instance||!active.attached||active.remainTime<=0)continue;
                if(active.ability!=null&&(bool)valid.GetValue(active.ability,null)){
                    s.retaliationTime=active.remainTime;s.retaliationDamage=(float)p.health.lastTakenDamage;
                }
                break;
            }
        }
    }
    internal static partial class Pilot {
        static float refundHp=-1,refundTime;
        static int openings,returned;
        static void WatchHealth(State s){
            if(s.frame==0){openings=returned=0;refundHp=-1;refundTime=0;}
            if(refundTime>0&&s.retaliationTime<=0&&s.hp>refundHp+.5f)returned++;
            if(s.retaliationTime>0 && refundTime<=0){openings++;refundHp=s.hp;}
            refundTime=s.retaliationTime;
        }
        static bool HoldResources(State s){
            // Losing a healable injury or stored charge may cost more than a swap shield.
            if(s.retaliationTime>0&&s.retaliationDamage>4)return true;
            if(s.fleshLimit<=0)return false;
            return s.gray>0 || s.flesh>0 || s.skill1Ready || s.skill2Ready;
        }
        static int Counter(State s,int i,bool near,bool face,int direction,float gap,float vertical,bool danger){
            if(s.retaliationTime<=0||s.hp>=s.maxHp-1||s.retaliationDamage<1||vertical>1.1f||s.enemies[13*i+12]!=0||s.evasion)return -1;
            if((s.actionType=="Skill"||s.actionType=="Swap") && s.motionTime<.68f)return -1;
            if(!face && gap<4.9f && s.grounded){
                Why="face for recovery";return direction;
            }
            if(Components.Dodge&&s.category=="Power" && s.dashReady && t-lastDodge>=10 && face && s.grounded &&
                (gap>1.85f&&gap<4.55f || gap<2f&&danger)){
                lastDodge=t;Why="counter on approach";return direction|Dash;
            }
            if(near&&s.grounded&&face && t-lastSwing>=4 && (priorKey&Attack)==0){
                lastSwing=t;Why="retaliate for recovery";return Attack;
            }
            return -1;
        }
    }
}
