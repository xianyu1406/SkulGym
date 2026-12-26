using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEngine;

namespace SkulGym {
#pragma warning disable 0649
    [Serializable] internal sealed class ShelfData {
        public int version;
        public string[] items;
        public float[] weights,shares,novel,uplift;
        public int[] costs;
    }
#pragma warning restore 0649
    internal static partial class Pilot {
        // Expected improvement from a new shelf, integrating over empirical offers.
        // Estimated prices come from earlier games, never the next hidden roll.
        sealed class StockOutlook {
            struct Option {
                public float gain,mass,deck;
                public int price,a,b;
            }
            readonly List<Option> possible=new List<Option>();
            ShelfData reference;
            int stamp;
            internal void Load(string file){
                possible.Clear();reference=null;stamp=-1;
                if(String.IsNullOrEmpty(file))return;
                reference=JsonUtility.FromJson<ShelfData>(File.ReadAllText(file));
                if(reference==null||(reference.version<1||reference.version>3)||reference.version>=2&&(reference.shares==null||reference.shares.Length!=20)||reference.version==3&&(reference.novel==null||reference.novel.Length!=15||reference.uplift==null||reference.uplift.Length!=reference.items.Length)||reference.items==null||reference.items.Length!=reference.weights.Length||reference.costs.Length!=20)
                    throw new InvalidDataException("Market observation shape");
            }
            int Signature(State s,Kit kit){
                unchecked{
                    int h=s.room*127+s.items.Length;
                    h=h*31+(s.skull??"").GetHashCode();h=h*17+(s.nextSkull??"").GetHashCode();
                    foreach(string slot in s.slots)h=h*33+(slot??"").GetHashCode();
                    for(int i=1;i<kit.count.Length;i++)h=h*19+kit.count[i];
                    return h;
                }
            }
            internal static float GoldValue(State s,int cash){
                // The value of one retained coin falls with liquidity and the number of remaining stores.
                int chapter=Math.Max(1,Chapter(s));
                // A normal fifth-chapter store is the last opportunity to turn money
                // into upgrades. Prioritise remaining purchasing power over hoarding.
                if(chapter>=5)return .00009f;
                float safety=chapter>=4?.78f:1;
                float scale=Math.Min(1.75f,(390+chapter*350f)/Math.Max(250,cash));
                float horizon=chapter>=4&&s.stage>=1?.48f:1f;
                return (.0012f+.0158f*scale)*safety*horizon;
            }
            internal void Estimate(State s,Kit kit,Bid b,string glyph,int cash){
                if(reference==null||cash<b.price||Chapter(s)<1)return;
                int h=Signature(s,kit),chapter=Math.Min(5,Chapter(s));
                if(h!=stamp){
                    stamp=h;possible.Clear();
                    float[] masses=new float[4];
                    if(reference.version>=2)for(int i=0;i<reference.items.Length;i++){
                        string[] row=reference.items[i].Split('|');
                        if(row.Length==4&&Array.IndexOf(s.items,row[0])<0)masses[Grade(row[3])]+=reference.weights[i];
                    }
                    for(int i=0;i<reference.items.Length;i++){
                        string[] f=reference.items[i].Split('|');
                        if(f.Length!=4||Array.IndexOf(s.items,f[0])>=0)continue;
                        var p=new Piece(f,0,kit.m,s);int replace;
                        float gain=kit.Gain(p,out replace);
                        int quality=Grade(f[3]),band=5*quality+chapter-1;
                        int price=reference.costs[band];
                        float mass=reference.weights[i];
                        if(reference.version>=2)mass*=reference.shares[band]/Math.Max(.001f,masses[quality]);
                        if(reference.version>=3&&Math.Abs(p.stat)<.0001f)gain+=reference.uplift[i];
                        possible.Add(new Option{gain=gain,mass=mass,deck=reference.weights[i],price=price,a=p.a,b=p.b});
                    }
                }
                float rate=GoldValue(s,cash-b.price);int key=Idx(glyph);
                if(!String.IsNullOrEmpty(glyph)&&key<=0)return;
                // Kit.Gain only considers a vacant slot whenever one exists.
                // Refresh opportunities use the same replacement condition as a real buy.
                bool occupied=Array.IndexOf(kit.pieces,null)<0;
                float total=0;
                var net=new List<KeyValuePair<float,float>>();
                foreach(var p in possible){
                    if(key!=0 && p.a!=key && p.b!=key)continue;
                    if(key==0&&p.price<=0)continue;
                    float u=key==0?(p.price<=cash-b.price?PurchaseCost.KnownOffer(occupied,p.gain,p.price*rate):0):Math.Max(0,p.gain);
                    float mass=key==0?p.mass:p.deck;
                    if(mass<=0)continue;
                    net.Add(new KeyValuePair<float,float>(u,mass));total+=mass;
                }
                if(net.Count<(key==0?12:3)||total<=0)return;
                if(reference.version>=3&&key==0){
                    int at=(chapter-1)*3;
                    float mass=reference.novel[at],hit=reference.novel[at+1],gain=reference.novel[at+2];
                    float avg=0;for(int grade=0;grade<4;grade++){
                        int z=5*grade+chapter-1;
                        avg+=reference.shares[z]*reference.costs[z];
                    }
                    if(mass>0&&mass<1&&cash-b.price>=avg){
                        // A previously unobserved offer can improve a full kit
                        // even if every known option now has low marginal value.
                        float added=total*mass/(1-mass);
                        net.Add(new KeyValuePair<float,float>(Math.Max(0,gain-rate*avg),added*hit));
                        net.Add(new KeyValuePair<float,float>(0,added*(1-hit)));
                        total+=added;
                    }
                }
                net.Sort((x,y)=>x.Key.CompareTo(y.Key));
                double cdf=0,expected=0,profit=0;
                int draws=key==0?4:1;
                foreach(var row in net){
                    double p=cdf+row.Value/total;
                    double probability=Math.Pow(p,draws)-Math.Pow(cdf,draws);
                    expected+=probability*row.Key;
                    if(row.Key>0)profit+=probability;
                    cdf=p;
                }
                double cost=rate*b.price;
                b.marginal=(float)(expected-cost);
                b.extra=String.Format(CultureInfo.InvariantCulture,"samples {0} / slots {1} / expected {2:F1} / cost {3:F1} / useful {4:F2}",net.Count,draws,expected,cost,profit);
                b.reason=key==0?"value of new shelf":"conditional inscription draw";
                // Search tolerance falls as the horizon closes and the free budget grows.
                float buffer=chapter==5?.05f:Math.Min(1.25f,.10f+3000f/Math.Max(1,cash-b.price));
                if(expected>cost+buffer && profit>(chapter==5?.012:.043)){
                    b.value=key==0?48+Math.Min(27,b.marginal*.43f):65+Math.Min(50,b.marginal);
                }else b.value=-100;
            }
        }
        static readonly StockOutlook outlook=new StockOutlook();
    }
}
