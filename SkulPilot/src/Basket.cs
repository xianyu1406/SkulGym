using System;
using System.Collections.Generic;
using System.Globalization;
namespace SkulGym {
    internal static partial class Pilot {
        // Exact search over simultaneously priced item subsets and inventory slots.
        // Slot order does not affect set bonuses. Reserve recovery funds up front
        // and do not spend unrealised salvage income. Re-plan after each receipt.
        sealed class Basket {
            internal sealed class Entry {
                public Piece item;public int id,price;
            }
            internal sealed class GlyphOffer {
                public string held;public int price,id;
            }
            internal class Result {
                public float gain,firstGain,noItems,single;
                public int tested,first,slot=-1,items,price;
                public string glyph="",summary="",firstGlyph="";public int glyphId;public float firstGlyphGain;
            }
            readonly Kit kit;
            readonly int budget;readonly float rate;
            readonly List<Entry> goods;
            readonly List<GlyphOffer> glyphs;
            readonly ISet<string> fixedKeys;
            readonly int[] empty=new int[9],slots=new int[9],occupied=new int[9];
            readonly Piece[] before=new Piece[9];
            readonly Entry[] pick=new Entry[9];
            readonly Result best=new Result();
            int free,used,qty,priced;
            float basis;
            public Basket(Kit inventory,int cash,List<Entry> offers,List<GlyphOffer> inscriptions,ISet<string> locked){
                kit=inventory;budget=cash;goods=offers;glyphs=inscriptions;fixedKeys=locked;
                for(int i=0;i<9;i++){
                    if(kit.pieces[i]==null)empty[free++]=i;else occupied[used++]=i;
                }
                basis=kit.Score();rate=StockOutlook.GoldValue(kit.s,budget);
            }
            int pairId;string pairFirst;float pairStart;
            float MaxGlyph(int cash,out string key,out int amount){
                pairId=0;pairFirst="";pairStart=0;
                float bestYield=0;key="";amount=0;
                foreach(var offer in glyphs){
                    if(offer.price>cash)continue;
                    float gain;string want=kit.BestGlyph(offer.held,fixedKeys,out gain);
                    float u=gain-rate*offer.price;
                    if(gain>=12&&u>bestYield&&want!=""){bestYield=u;key=want;amount=offer.price;}
                }
                if(glyphs.Count==2 && glyphs[0].price+glyphs[1].price<=cash){
                    int cost=glyphs[0].price+glyphs[1].price;
                    for(int j=0;j<2;j++){
                        string a,b;float first;
                        float score=kit.TwoGlyphs(glyphs[j].held,glyphs[1-j].held,fixedKeys,out a,out b,out first);
                        float v=score-cost*rate;
                        if(a==""||b==""||v<=bestYield+.001f&&!(pairFirst!=""&&Math.Abs(v-bestYield)<=.001f&&first>pairStart))continue;
                        bestYield=v;key=a+" + "+b;amount=cost;
                        pairId=glyphs[j].id;pairFirst=a;pairStart=first;
                    }
                }
                return bestYield;
            }
            void Score(){
                best.tested++;
                for(int j=0;j<qty;j++)before[j]=kit.Set(slots[j],pick[j].item);
                float delta=kit.Score()-basis;
                string glyph;int price;
                float added=MaxGlyph(budget-priced,out glyph,out price);
                float value=delta+added-rate*priced-4*Math.Max(0,qty-free);
                for(int j=qty-1;j>=0;j--)kit.Set(slots[j],before[j]);
                if(qty==1&&value>best.single)best.single=value;
                if(value<=best.gain+.001f)return;
                // Of the purchases in the winning set, take the best immediate
                // transition first to limit exposure to a cancelled second purchase.
                int p=0,pos=-1;float first=float.NegativeInfinity;
                for(int k=0;k<qty;k++)for(int j=0;j<(free>0?1:qty);j++){
                    var old=kit.Set(slots[j],pick[k].item);
                    float change=kit.Score()-basis-rate*pick[k].price;
                    kit.Set(slots[j],old);
                    if(change>first){first=change;p=k;pos=slots[j];}
                }
                best.gain=value;best.slot=free>0?-1:pos;best.items=qty;best.first=pick[p].id;
                best.firstGain=first+rate*pick[p].price;best.glyph=glyph;best.price=priced+price;
                string label="";
                for(int j=0;j<qty;j++)label+=(j==0?"":" + ")+pick[j].item.name;
                if(glyph!="")label+=" + glyph "+glyph;
                best.summary=label;
            }
            void Discard(int depth,int from){
                if(depth==qty){Score();return;}
                if(depth<free){
                    slots[depth]=empty[depth];Discard(depth+1,0);return;
                }
                int stop=used-(qty-depth);
                for(int i=from;i<=stop;i++){
                    slots[depth]=occupied[i];Discard(depth+1,i+1);
                }
            }
            public Result Solve(){
                string none;int price;best.noItems=best.gain=best.single=MaxGlyph(budget,out none,out price);
                if(pairFirst!=""){
                    best.glyph=none;best.price=price;best.firstGlyph=pairFirst;
                    best.glyphId=pairId;best.firstGlyphGain=pairStart;
                }
                if(goods.Count>6)return best;
                for(int mask=1;mask<(1<<goods.Count);mask++){
                    priced=qty=0;
                    for(int i=0;i<goods.Count;i++)if((mask&(1<<i))!=0){
                        pick[qty++]=goods[i];priced+=goods[i].price;
                    }
                    if(priced<=budget)Discard(0,0);
                }
                return best;
            }
        }
        static int basketSpend;
        static void BudgetBasket(State s,Kit kit,Dictionary<int,Piece> candidates,ISet<string> locked){
            basketSpend=0;
            if(s.gold<=reserve)return;
            int cash=s.gold-reserve;
            var shelf=new List<Basket.Entry>();
            var glyphs=new List<Basket.GlyphOffer>();
            foreach(var g in candidates){
                Bid entry=offers[g.Key];
                if(entry.price>0&&entry.price<=cash&&entry.currency=="Gold")
                    shelf.Add(new Basket.Entry{item=g.Value,id=g.Key,price=entry.price});
            }
            foreach(var bid in offers.Values){
                if(bid.kind!="InscriptionSynthesisEquipmentSlot"||bid.currency!="Gold"||fixedGlyphs.Contains(bid.id)||bid.price>cash)continue;
                var v=bid.offer.Split('|');
                if(v.Length>=2)glyphs.Add(new Basket.GlyphOffer{held=v[1],price=bid.price,id=bid.id});
            }
            if(shelf.Count+glyphs.Count<2)return;
            var plan=new Basket(kit,cash,shelf,glyphs,locked).Solve();
            if(plan.price>cash)return;
            if(plan.gain>0)basketSpend=plan.price;
            if(plan.items==0){
                Bid first;
                if(plan.firstGlyph!=""&&offers.TryGetValue(plan.glyphId,out first)){
                    first.extra=plan.firstGlyph;first.action="glyph "+plan.firstGlyph;
                    first.marginal=plan.firstGlyphGain;first.combo=plan.noItems;
                    first.reason="two inscription levels";
                    float chosen=first.value;
                    foreach(var choice in glyphs)chosen=Math.Max(chosen,offers[choice.id].value);
                    first.value=Math.Max(chosen+6,96+Math.Min(118,plan.gain));
                }
                return;
            }
            if(plan.gain<=plan.noItems+.1f)return;
            if(plan.items==1&&plan.glyph==""||plan.items>1&&plan.gain<plan.single+1.0f)return;
            Bid act=offers[plan.first];
            // A joint order can start with a previously unattractive item. Keep
            // a conservative limit on the temporary regression of a full build.
            if(plan.firstGain< -16f || plan.firstGain<0&&plan.gain<plan.noItems+8f)return;
            act.replace=plan.slot;act.marginal=plan.firstGain;
            act.combo=plan.gain-plan.noItems;
            act.extra=plan.summary+String.Format(CultureInfo.InvariantCulture," / spend {0} of {1} / sets {2} / net {3:F1}",plan.price,cash,plan.tested,act.combo);
            act.reason=plan.glyph!=""?"joint equipment and inscription":"joint shelf allocation";
            act.value=Math.Max(act.value,81+Math.Min(92,act.combo));
        }
    }
}
