using System;
using System.Globalization;
using System.Collections.Generic;
using HarmonyLib;
using Level;
namespace SkulGym {
    internal static class VisibleOffer {
        static readonly System.Reflection.FieldInfo purchased=AccessTools.Field(typeof(PurchasableCurrency),"_type");
        static readonly System.Reflection.FieldInfo amount=AccessTools.Field(typeof(PurchasableCurrency),"_amount");
        static readonly System.Reflection.FieldInfo pieces=AccessTools.Field(typeof(PurchasableCurrency),"_count");
        static readonly System.Reflection.FieldInfo heal=AccessTools.Field(typeof(Potion),"_healAmount");
        static readonly System.Reflection.FieldInfo boughtHeal=AccessTools.Field(typeof(PurchasablePotion),"_healAmount");
        internal static void Observe(State s,InteractiveObject obj,int i) {
            if(obj is PurchasableCurrency && amount!=null && pieces!=null && purchased!=null){
                // Count is the number of particles, not the value of every particle.
                s.stock[i]="Wallet|"+purchased.GetValue(obj)+"|"+amount.GetValue(obj)+"|"+pieces.GetValue(obj);
            }else if(obj is Potion && heal!=null)s.stock[i]="Heal|"+heal.GetValue(obj);
            else if(obj is PurchasablePotion && boughtHeal!=null)s.stock[i]="Heal|"+boughtHeal.GetValue(obj);
        }
    }
    internal static partial class Pilot {
        // Compare present and delayed options in the same unit as equipment gain.
        // Scenarios use empirical earnings already fitted from development runs.
        static float BoneOpportunity(State s,Evolutions sequence,int lower,int higher,out string evidence) {
            var low=sequence.Solve(lower);var high=sequence.Solve(higher);
            float immediate=Math.Max(0,high.gain-high.reserved-low.gain+low.reserved);
            float option=Math.Max(0,high.gain-low.gain),next=0,later=0;
            int thresholds=0,samples=0;
            bool magnet=s.tech!=null&&Array.IndexOf(s.tech,"BoneParticleMagnetoscope")>=0;
            for(int horizon=0;horizon<2;horizon++){
                float change=0;int seen=0;
                for(int i=0;i<12;i++){
                    int income=FutureRanks.Draw(magnet,Chapter(s),s.stage,s.path,horizon,i);
                    if(income<0)continue;
                    var keep=sequence.Solve(higher+income);
                    var spend=sequence.Solve(lower+income);
                    change+=Math.Max(0,keep.gain-spend.gain);
                    if(keep.spent>spend.spent)thresholds++;
                    seen++;
                }
                samples+=seen;float future=seen==0?option:change/seen;
                if(horizon==0)next=future;else later=future;
            }
            bool atUpgrade=false;
            for(int i=0;i<s.objectCount;i++)if(s.objectNames[i].StartsWith("Arachne/")&&Usable(s,i)>0)atUpgrade=true;
            float value=atUpgrade?.60f*option+.29f*next+.11f*later:.21f*option+.48f*next+.31f*later;
            if(atUpgrade)value=Math.Max(immediate,Math.Max(next,value));
            evidence=String.Format(CultureInfo.InvariantCulture,"spendable {0}->{1} / rank now {2:F2}, next {3:F2}, later {4:F2} / crosses {5}/{6}",lower,higher,immediate,next,later,thresholds,samples);
            return value;
        }
        static LiquidUse liquidity;
        static void ReadLiquidity(string menu){
            liquidity=null;
            if(String.IsNullOrEmpty(menu))return;
            string path=System.IO.Path.Combine(System.IO.Path.GetDirectoryName(menu),"opportunity.json");
            if(!System.IO.File.Exists(path))return;
            var model=UnityEngine.JsonUtility.FromJson<LiquidUse>(System.IO.File.ReadAllText(path));
            model.Validate();liquidity=model;
        }
        // Apply the forecast only to an optional resource offer when all
        // currently selected purchases remain affordable. Never discount the
        // quoted price, increase the wallet, or use a future receipt as cash.
        static void ConsiderWallet(State s){
            if(liquidity==null||!Has(s.map,"BlackMarket"))return;
            int cash=s.gold-reserve;
            foreach(var gift in offers.Values){
                if(gift.kind!="PurchasableCurrency"||gift.offer==null||!gift.offer.StartsWith("Wallet|Bone|")||
                   gift.currency!="Gold"||gift.price<=0||gift.price>cash||String.IsNullOrEmpty(gift.extra)||
                   (gift.reason!="keep liquidity"&&gift.reason!="advance a purchase"))continue;
                int committed=basketSpend;
                foreach(var option in offers.Values){
                    if(option==gift||option.value<=0||option.price<=0||option.kind=="AbilityBuffDisplay")continue;
                    if(option.currency!="Gold"&&option.kind!="CollectorReroll")continue;
                    if(option.price<=cash)committed=Math.Max(committed,option.price);
                }
                float fraction=liquidity.Displaced(Chapter(s),s.stage,cash,gift.price,committed);
                float debit=BudgetFrontier.Debit(cash,gift.price,delegate(int n){return StockOutlook.GoldValue(s,n);});
                gift.marginal+=debit*(1-fraction);
                gift.extra+=String.Format(CultureInfo.InvariantCulture,
                    " / visible plan {0} / displaced {1:F4} / adjusted debit {2:F3}",committed,fraction,debit*fraction);
                gift.reason=gift.marginal>.4f?"advance a purchase":"keep liquidity";
                if(gift.marginal>.4f)gift.value=72+Math.Min(76,gift.marginal);
            }
        }
        static void EstimateWallet(State s,Bid b,ref Evolutions next){
            string[] f=(b.offer??"").Split('|');int amount,count;
            b.action="resource";b.reason="unverified quantity";
            if(f.Length!=4||f[0]!="Wallet"||!Int32.TryParse(f[2],out amount)||!Int32.TryParse(f[3],out count)||amount<=0||count<=0)return;
            b.action="resource "+f[1]+" "+amount;
            if(b.price<0||b.currency!="Gold"){b.reason="do not spend another currency";return;}
            int cash=s.gold-reserve;
            if(cash<b.price){b.reason="protect healing budget";return;}
            float cost=StockOutlook.GoldValue(s,cash-b.price)*b.price;float benefit=0;
            if(f[1]=="Bone"){
                if(next==null)next=new Evolutions(s);
                string proof="no remaining upgrade location";
                if(Chapter(s)<5)benefit=JointValue(s,next,s.bones,s.bones+amount,out proof);
                cost=BudgetFrontier.Debit(cash,b.price,delegate(int x){return StockOutlook.GoldValue(s,x);});
                b.extra=proof;
            }else if(f[1]=="Gold")benefit=amount*StockOutlook.GoldValue(s,cash);
            else if(f[1]=="HeartQuartz"&&Chapter(s)<5)benefit=Math.Min(15,amount*3);
            else {b.reason="resource has no eligible use";return;}
            b.marginal=benefit-cost;
            b.extra+=" / option "+benefit.ToString("F2",CultureInfo.InvariantCulture)+" / liquidity "+cost.ToString("F2",CultureInfo.InvariantCulture);
            b.reason=b.marginal>.4f?"advance a purchase":"keep liquidity";
            if(b.marginal>.4f)b.value=72+Math.Min(76,b.marginal);
        }
        static void EstimateBlessing(State s,Bid b,ref Evolutions next){
            var f=(b.offer??"").Split('|');int level,limit;
            b.reason="no available level";b.action="bone "+(f.Length>1?f[1]:"unknown");
            if(f.Length<4||b.price<=0||!Int32.TryParse(f[2],out level)||!Int32.TryParse(f[3],out limit)||level>=limit)return;
            if(s.bones<b.price){b.reason="fragment shortfall";return;}
            if(next==null)next=new Evolutions(s);
            string proof;
            float delay=BoneOpportunity(s,next,s.bones-b.price,s.bones,out proof);
            if(Chapter(s)>=5){
                var full=next.Solve(s.bones);var after=next.Solve(s.bones-b.price);
                delay=Math.Max(0,full.gain-full.reserved-after.gain+after.reserved);
            }
            float current=0,updated=0;
            if(f.Length>5){
                float.TryParse(f[4],NumberStyles.Float,CultureInfo.InvariantCulture,out current);
                float.TryParse(f[5],NumberStyles.Float,CultureInfo.InvariantCulture,out updated);
            }
            float gain=updated-current;
            bool hp=Has(f[1],"Health"),power=Has(f[1],"Damage");
            float fallback=hp?12:power?.12f:.065f;
            if(gain<=0)gain=fallback/(1+.12f*level);
            float utility=StepUtility(s,f[1],current,gain,0);
            b.marginal=utility-delay;
            b.extra=String.Format(CultureInfo.InvariantCulture,"rank price {0:F2} / stat value {1:F2} / level {2} / change {3:F3} / {4}",delay,utility,level,gain,proof);
            b.reason=utility>delay?"immediate benefit":"future awakening";
            if(utility>delay+.12f)b.value=72+Math.Min(74,2*b.marginal);
        }
        // A free item/weapon with a real quote will be converted by the
        // game's map transfer. Walking to it only helps if we need that
        // currency before leaving or if collection itself gates progress.
        static void PriceLiquidation(State s){
            bool door=false;
            for(int i=0;i<s.objectCount;i++)if(Usable(s,i)>0&&ExitOnMap(s,i))door=true;
            if(!door)return;
            foreach(var b in offers.Values){
                if(!b.discard||b.price!=0||b.kind!="DroppedGear"||b.value<=0||s.discardQuote[b.index]<=0||!s.canSalvage[b.index])continue;
                string line=b.offer??"";
                bool item=line.StartsWith("Item|"),head=line.StartsWith("Weapon|");
                if(!item&&!head)continue;
                string wallet=item?"Gold":"Bone";int cash=item?s.gold:s.bones;
                bool local=false;
                foreach(var option in offers.Values){
                    if(option.currency!=wallet||option.id==b.id||option.price<=cash)continue;
                    if(option.price<=cash+s.discardQuote[b.index]&&option.kind!="CollectorReroll"&&!option.discard){
                        local=true;break;
                    }
                }
                if(!local){b.value=-100;b.reason="settle on map transfer";b.action="leave "+wallet+" "+s.discardQuote[b.index];}
            }
        }
    }
}
