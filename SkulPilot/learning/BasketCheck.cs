using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Web.Script.Serialization;
namespace SkulGym {
    internal static partial class Pilot {
        static readonly HashSet<int> fixedGlyphs=new HashSet<int>();
#pragma warning disable 0649
        class ShelfCase {
            public State state;public string run;public int frame;
            public string[] stock,held;
            public int[] fees,glyph;
            public int cash;
        }
#pragma warning restore 0649
        static int evaluated,different,joint,viaGlyph,complete,bruteCount,improved,pairPlans,realPairs,brutePairs;
        static bool strict;
        static readonly List<string> examples=new List<string>();
        static float Brute(Kit kit,List<Basket.Entry> options,List<Basket.GlyphOffer> extras,HashSet<string> locked,int budget,float rate,int price,float basis,int item,int used,int lost){
            if(price>budget)return float.NegativeInfinity;
            float current=kit.Score()-basis-price*rate-4*lost,best=current;
            foreach(var g in extras){
                if(price+g.price>budget)continue;
                float extra;kit.BestGlyph(g.held,locked,out extra);
                if(extra>=12)best=Math.Max(best,current+extra-g.price*rate);
            }
            if(extras.Count==2&&price+extras[0].price+extras[1].price<=budget){
                float total=kit.Score();
                for(int j=0;j<2;j++){
                    int a=Idx(extras[j].held),b=Idx(extras[1-j].held);
                    if(a>0)kit.count[a]--;
                    for(int g=1;g<names.Length;g++){
                        if(kit.count[g]<=0||locked.Contains(names[g])||g==23||g==29||g==34||g==35||g==a)continue;
                        kit.count[g]++;float half=kit.Score();
                        if(half-total>=12){
                            if(b>0)kit.count[b]--;
                            for(int h=1;h<names.Length;h++){
                                if(kit.count[h]<=0||h==g||h==23||h==29||h==34||h==35||h==b||locked.Contains(names[h]))continue;
                                kit.count[h]++;float full=kit.Score();kit.count[h]--;
                                if(full-half>=12)best=Math.Max(best,current+full-total-rate*(extras[0].price+extras[1].price));
                            }
                            if(b>0)kit.count[b]++;
                        }
                        kit.count[g]--;
                    }
                    if(a>0)kit.count[a]++;
                }
            }
            if(item>=options.Count)return best;
            best=Math.Max(best,Brute(kit,options,extras,locked,budget,rate,price,basis,item+1,used,lost));
            if(price+options[item].price>budget)return best;
            int vacant=Array.IndexOf(kit.pieces,null);
            for(int i=0;i<9;i++){
                if((used&(1<<i))!=0 || (vacant>=0&&vacant!=i))continue;
                var old=kit.Set(i,options[item].item);
                float value=Brute(kit,options,extras,locked,budget,rate,price+options[item].price,basis,item+1,used|(1<<i),lost+(old==null?0:1));
                best=Math.Max(best,value);
                kit.Set(i,old);
            }
            return best;
        }
        static void Exercise(ShelfCase test){
            var s=test.state;SnapshotStats(s);
            var kit=new Kit(s);
            var before=(Piece[])kit.pieces.Clone();var counts=(int[])kit.count.Clone();float score=kit.Score();
            var goods=new List<Basket.Entry>();var glyphs=new List<Basket.GlyphOffer>();var keys=new HashSet<string>(test.held);
            for(int i=0;i<test.stock.Length;i++)
                goods.Add(new Basket.Entry{item=new Piece(test.stock[i].Split('|'),0,kit.m,s),price=test.fees[i],id=i});
            for(int i=0;i<test.glyph.Length;i++)
                glyphs.Add(new Basket.GlyphOffer{held=test.held[i],price=test.glyph[i]});
            float low=-.00001f;int maxCost=test.fees.Sum()+test.glyph.Sum();
            foreach(int cash in new[]{0,test.fees.Min()-1,test.cash,maxCost+test.cash}.OrderBy(k=>k)){
                var result=new Basket(kit,cash,goods,glyphs,keys).Solve();
                evaluated++;
                if(result.glyph.Contains(" + ")){
                    string[] named=result.glyph.Split(new[]{" + "},StringSplitOptions.None);
                    if(named.Length!=2||named[0]==named[1]||test.glyph.Length!=2||result.price<test.glyph.Sum()||keys.Contains(named[0])||keys.Contains(named[1]))throw new Exception("two-slot legality");
                    pairPlans++;
                    if(cash==test.cash){
                        realPairs++;examples.Add(test.run+"@"+test.frame+"|"+result.glyph+"|"+result.price+"|"+result.items);
                    }
                    if(strict || cash==test.cash){
                        float exact=Brute(kit,goods,glyphs,keys,cash,StockOutlook.GoldValue(s,cash),0,score,0,0,0);
                        if(Math.Abs(exact-result.gain)>.003f)different++;
                        brutePairs++;
                    }
                }
                if(!kit.pieces.SequenceEqual(before)||!kit.count.SequenceEqual(counts)||kit.Score()!=score)throw new Exception("non-reversible inventory edit");
                if(result.price>cash||result.price<0||result.items>goods.Count||result.gain<low-.001f)throw new Exception("invalid cost or monotonicity");
                if(cash<test.fees.Min() && result.items!=0)throw new Exception("unaffordable purchase");
                if(result.items>0 && (result.price<test.fees[result.first]||(kit.len==9)!=(result.slot>=0)))throw new Exception("invalid first action");
                low=result.gain;
                if(cash==test.cash){
                    if(result.items>1)joint++;
                    if(result.glyph!=""&&result.items>0)viaGlyph++;
                    if(result.gain>result.single+1)improved++;
                    if(kit.len==9)complete++;
                    if(bruteCount<72 && result.tested>2 && kit.len==9){
                        var value=Brute(kit,goods,glyphs,keys,cash,StockOutlook.GoldValue(s,cash),0,score,0,0,0);
                        if(Math.Abs(value-result.gain)>.003f)different++;
                        bruteCount++;
                    }
                }
            }
        }
        public static void CheckBaskets(string[] args){
            strict=args.Length>2;
            Evidence.Start(args[1]);var js=new JavaScriptSerializer();
            foreach(var line in File.ReadLines(args[0]))Exercise(js.Deserialize<ShelfCase>(line));
            Console.WriteLine(js.Serialize(new{budgets=evaluated,fullTests=complete,pairs=joint,includesGlyph=viaGlyph,betterByOne=improved,exactChecks=bruteCount,mismatch=different,two=pairPlans,actualPairs=realPairs,pairedChecks=brutePairs,examples=examples}));
            if(different>0||evaluated<10||bruteCount<1||pairPlans>0&&brutePairs==0)throw new Exception("failed shelf search");
        }
    }
    internal static class BasketMain { public static void Main(string[] args){Pilot.CheckBaskets(args);} }
}
