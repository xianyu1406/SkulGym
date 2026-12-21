using System;
using System.Globalization;
namespace SkulGym {
    public sealed partial class State {
        public int[] discardQuote;
    }
    internal static partial class Pilot {
        // The public discard amount is the base reward. Additional gold effects,
        // delayed coin pickups and a missed interaction change the final receipt.
        static void CompareDiscard(State s,int index,Bid offer,string[] data,Kit kit,ref Evolutions next){
            if(offer.price!=0||!s.canSalvage[index]||s.discardQuote==null||index>=s.discardQuote.Length)return;
            int quantity=s.discardQuote[index];
            if(quantity<=0){
                if(offer.discard){offer.value=-100;offer.reason="no conversion proceeds";}
                return;
            }
            string type=data[0],unit;
            float yieldValue=0;
            if(type=="Item"){
                unit="Gold";
                yieldValue=quantity*StockOutlook.GoldValue(s,Math.Max(0,s.gold-reserve));
                // The empty-slot case still admits unusable or harmful offers.
                if(offer.value<0&&offer.marginal<=0 && kit.len<9 && !offer.discard){
                    offer.discard=true;offer.action="salvage "+data[1];
                }
                if(kit.len==9 && offer.value<0 && offer.marginal<=4 && !offer.discard){
                    offer.discard=true;offer.action="salvage "+data[1];
                }
                if(!offer.discard)return;
                offer.value=43+Math.Min(24,yieldValue);
            }else if(type=="Weapon"){
                if(!offer.discard)return;
                unit="Bone";
                if(next==null)next=new Evolutions(s);
                float delta=next.Solve(s.bones+quantity).gain-next.Solve(s.bones).gain;
                yieldValue=Math.Max(0,delta);
                offer.value+=Math.Min(22,yieldValue);
            }else{
                if(!offer.discard||type!="Quintessence")return;
                unit="Health";
                yieldValue=(float)Math.Log(1.0+quantity/Math.Max(1.0,s.maxHp))*100;
                offer.value+=Math.Min(18,yieldValue);
            }
            string prior=type=="Weapon"?offer.extra:"";
            offer.reason="compare conversion yields";
            offer.extra=String.Format(CultureInfo.InvariantCulture,"discard {0} {1} / worth {2:F3} / equipment {3:F2}",quantity,unit,yieldValue,offer.marginal);
            if(!String.IsNullOrEmpty(prior))offer.extra+=" / "+prior;
        }
    }
}
