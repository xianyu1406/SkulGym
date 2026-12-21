using System;
using System.Collections.Generic;
using System.Globalization;
using Characters;
using Characters.Abilities;
using Level;
using HarmonyLib;

namespace SkulGym {
    public sealed partial class State {
        public float curse;
    }
    internal static class FieldService {
        static readonly System.Reflection.FieldInfo gift=AccessTools.Field(typeof(DeathKnightReward),"_abilityName");
        static readonly System.Reflection.FieldInfo grant=AccessTools.Field(typeof(DeathKnightReward),"_stack");
        static readonly System.Reflection.FieldInfo benefit=AccessTools.Field(typeof(PurchasableSavableAbility),"_abilityName");
        static readonly System.Reflection.FieldInfo quantity=AccessTools.Field(typeof(PurchasableSavableAbility),"_stack");
        internal static void Read(State s,InteractiveObject offer,int i){
            bool free=offer is DeathKnightReward;
            if(!free&&!(offer is PurchasableSavableAbility))return;
            var id=(free?gift:benefit).GetValue(offer);
            float amount=(float)(free?grant:quantity).GetValue(offer);
            s.stock[i]="Service|"+id.ToString()+"|"+amount.ToString("G4",CultureInfo.InvariantCulture);
        }
        public static void Track(State s,Character actor){
            var manager=actor.playerComponents.savableAbilityManager;
            if(manager!=null)s.curse=manager.GetStack(SavableAbilityManager.Name.Curse);
        }
    }
    internal static partial class Pilot {
        // These adapters identify a service by its public interaction type. Resource demand,
        // remaining budget and travel costs decide whether to visit. No random reward is read.
        static bool FieldOffer(State s,Bid b,Kit kit){
            string reward="";
            float value=0;
            switch(b.kind){
                case "CleansingObject":
                    reward="cleanse";value=s.curse>0?50+Math.Min(100,s.curse*18):0;break;
                case "HarpyWarrior":
                    reward="fragments";value=kit.chapter<4||s.stage==0?62:14;break;
                case "HalflingGirl":
                    reward="meal";value=22+105*(1-s.hp/Math.Max(1,s.maxHp));break;
                case "MagicalSlime":
                    reward="duplicate";value=kit.len>0?31+Math.Min(40,kit.baseScore/Math.Max(1,kit.len)*.48f):0;break;
                case "FieldFox":
                    reward="skull";value=String.IsNullOrEmpty(s.nextSkull)?115:61;break;
                case "FieldDruid":
                    reward="essence";value=s.hasEssence?31:76;break;
                case "FieldDeathKnight":reward="guard";value=32+38*(1-s.hp/Math.Max(1,s.maxHp));break;
                case "FieldOgre":reward="supplies";value=kit.len<8?72:46;break;
                case "FogWolf":reward="buff";value=37;break;
                case "DeathKnightReward":case "PurchasableSavableAbility":
                    var fields=b.offer.Split('|');
                    if(fields.Length!=3||fields[0]!="Service")return false;
                    float amount;if(!float.TryParse(fields[2],NumberStyles.Float,CultureInfo.InvariantCulture,out amount))return false;
                    reward=fields[1];
                    if(reward=="PurchasedMaxHealth"||reward=="LifeChange")value=120*Math.Max(amount,0)/Math.Max(100,s.maxHp);
                    else if(reward=="PurchasedShield")value=74*Math.Max(amount,0)/Math.Max(1,s.hp+s.shield);
                    else if(reward!="Curse")value=18;
                    break;
                default:return false;
            }
            float expense=StockOutlook.GoldValue(s,s.gold-reserve)*b.price;
            b.reason="optional service";b.action="service "+reward;
            b.marginal=value-expense;
            if(value>0 && (b.price==0 || b.currency=="Gold"&&s.gold-reserve>=b.price && value>expense+2))
                b.value=39+Math.Min(120,b.marginal);
            return true;
        }
    }
}
