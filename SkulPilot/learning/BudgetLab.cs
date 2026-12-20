// Emit the undominated slot choices for each item mask and up to one extra glyph.
// This offline program uses the same Piece, Kit, and Basket classes as the controller.
using System;
using System.Collections.Generic;
using System.Linq;
using System.IO;
using System.Web.Script.Serialization;
namespace SkulGym {
    internal static partial class Pilot {
#pragma warning disable 0649
        internal class Record {
            public State state;public int[] fees,glyph;public string[] stock,held;
            public float[] stat;public int cash;
        }
#pragma warning restore 0649
        internal class Plan {
            public int mask,cost;
            public string glyph;
            public float utility;
            public string[] dropped;
        }
        internal sealed class Lab {
            Kit kit;
            Record input;
            HashSet<string> locked;
            int[] indices=new int[9];
            Piece[] before=new Piece[9];
            int n,free;
            List<Basket.Entry> items=new List<Basket.Entry>();
            List<Basket.GlyphOffer> choices=new List<Basket.GlyphOffer>();
            Dictionary<string,Plan> best=new Dictionary<string,Plan>();
            public Lab(Record r){
                input=r;SnapshotStats(r.state);kit=new Kit(r.state);
                locked=new HashSet<string>(r.held);
                for(int i=0;i<r.stock.Length;i++){
                    var p=new Piece(r.stock[i].Split('|'),0,kit.m,r.state);
                    p.direct+=.72f*r.stat[i];
                    items.Add(new Basket.Entry{item=p,id=i,price=r.fees[i]});
                }
                for(int j=0;j<r.glyph.Length;j++)choices.Add(new Basket.GlyphOffer{price=r.glyph[j],held=r.held[j]});
                free=9-kit.len;
            }
            void Consider(int mask,int price,string glyph,float utility){
                string key=mask+"@"+price;
                Plan prev;
                if(best.TryGetValue(key,out prev)&&prev.utility>=utility)return;
                var dropped=before.Take(n).Where(p=>p!=null).Select(p=>p.name).ToArray();
                best[key]=new Plan{mask=mask,cost=price,glyph=glyph,utility=utility,dropped=dropped};
            }
            void Visit(int mask,int k,int from,int cost,int depth){
                if(k==items.Count){
                    float delta=kit.Score()-kit.baseScore-4*Math.Max(0,depth-free);
                    n=depth;
                    Consider(mask,cost,"",delta);
                    foreach(var g in choices){
                        float more;string word=kit.BestGlyph(g.held,locked,out more);
                        if(more>=12&&word!="")Consider(mask,cost+g.price,word,delta+more);
                    }
                    if(choices.Count==2){
                        for(int j=0;j<2;j++){
                            string a,b;float first;
                            float more=kit.TwoGlyphs(choices[j].held,choices[1-j].held,locked,out a,out b,out first);
                            if(a!=""&&b!="")Consider(mask,cost+choices[0].price+choices[1].price,a+" + "+b,delta+more);
                        }
                    }
                    return;
                }
                if((mask&(1<<k))==0){Visit(mask,k+1,from,cost,depth);return;}
                int gap=Array.IndexOf(kit.pieces,null);
                for(int i=gap>=0?gap:from;i<(gap>=0?gap+1:9);i++){
                    bool newSlot=false;
                    for(int t=0;t<depth;t++)if(indices[t]==i)newSlot=true;
                    if(newSlot)continue;
                    indices[depth]=i;before[depth]=kit.Set(i,items[k].item);
                    Visit(mask,k+1,gap>=0?from:i+1,cost+items[k].price,depth+1);
                    kit.Set(i,before[depth]);
                }
            }
            public object Solve(){
                for(int m=0;m<1<<items.Count;m++)Visit(m,0,0,0,0);
                float maxError=0;var tests=new List<float[]>();
                int cap=Math.Max(input.cash,input.fees.Sum()+input.glyph.Sum());
                foreach(int budget in Enumerable.Range(0,41).Select(i=>cap*i/40).Concat(new[]{input.cash})){
                    var expected=new Basket(kit,budget,items,choices,locked).Solve();
                    float lambda=StockOutlook.GoldValue(input.state,budget);
                    float optimal=best.Values.Where(p=>p.cost<=budget).Max(p=>p.utility-p.cost*lambda);
                    maxError=Math.Max(maxError,Math.Abs(optimal-expected.gain));
                    tests.Add(new[]{(float)budget,expected.gain});
                }
                if(maxError>.004f)throw new Exception("offline planner mismatch "+maxError);
                return new{plans=best.Values.OrderBy(q=>q.cost).ToArray(),test=tests.ToArray(),diff=maxError};
            }
        }
        internal static void RunLab(string[] args){
            Evidence.Start(args[1]);var js=new JavaScriptSerializer();
            foreach(var line in File.ReadLines(args[0])){
                var row=js.Deserialize<Record>(line);
                var lab=new Lab(row);
                Console.WriteLine(js.Serialize(lab.Solve()));
            }
        }
    }
    class LabMain {public static void Main(string[] args){Pilot.RunLab(args);}}
}
