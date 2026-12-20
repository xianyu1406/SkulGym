using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using UnityEngine.UI;
using UI.Upgrades;
using Ref=Characters.Gear.Upgrades.UpgradeResource.Reference;

namespace SkulGym {
    internal static partial class Pilot {
        sealed class Investment {
            public Ref ability;
            public Selectable button;
            public int level;
            public float value;
        }
        sealed class Allocation {
            public float gain;
            public int[] steps;
        }
        static void InspectPower(State s,Ref r,Selectable button,List<Investment> menu,List<string> labels){
            if(r==null||!IsMenu(button))return;
            int level=r.GetCurrentLevel();
            string title=r.name+"/"+r.displayName;
            labels.Add(title+" L"+level+"/"+r.maxLevel+" ["+String.Join(",",Array.ConvertAll(r.prices??new int[0],x=>x.ToString()))+"]");
            if(level>=r.maxLevel || r.type.ToString()=="Cursed" || r.price<=0 || r.prices==null || level>=r.prices.Length)return;
            if(level==0&&s.upgrades!=null && s.upgrades.Length>=4)return;
            int misses;if(bought.TryGetValue(r.name,out misses)&&misses>=3)return;
            float prior=PowerScore(s,title,level,r.price);
            if(prior<1)return;
            if(Has(r.name,"Piety")){
                bool sustain=false;
                if(s.inscriptions!=null)foreach(var row in s.inscriptions){
                    var fields=row.Split('|');if(fields.Length<4||fields[3]=="0")continue;
                    if(fields[0]=="Revenge"||fields[0]=="Relic")sustain=true;
                }
                if(!sustain && s.slots!=null)sustain=s.slots.Count(x=>Has(x,"|Revenge|"))>=2;
                prior+=sustain?4:-14;
            }
            if(Has(r.name,"SuperBaby")&&s.revives>=1)prior+=11;
            if(menu.Any(v=>v.ability.name==r.name))return;
            menu.Add(new Investment{ability=r,button=button,level=level,value=prior});
        }
        // Jointly allocate heart quartz across new slots and upgrades. Refit after every verified payment.
        // States track remaining slots and total price. Only the first action of the best bundle is executed.
        static Investment ChoosePower(State s,List<Investment> menu){
            menu.Sort((a,b)=>String.CompareOrdinal(a.ability.name,b.ability.name));
            int budget=Math.Max(0,Math.Min(99,s.quartz)),n=menu.Count;
            int slots=Math.Max(0,4-(s.upgrades==null?0:s.upgrades.Length));
            if(n==0||budget==0)return null;
            Allocation[,] table=new Allocation[slots+1,budget+1];
            table[0,0]=new Allocation{steps=new int[n]};
            float opportunity=0;
            var newPlans=menu.Where(p=>p.level==0).OrderByDescending(p=>p.value).ToList();
            if(newPlans.Count>slots && slots>0){
                float scarcity=Chapter(s)<=2?.67f:Chapter(s)==3?.38f:0;
                opportunity=scarcity*newPlans[slots-1].value;
            }
            for(int i=0;i<n;i++){
                var p=menu[i];int frees=p.level==0?1:0;
                for(int a=slots-frees;a>=0;a--)for(int w=budget-1;w>=0;w--){
                    var prev=table[a,w];if(prev==null)continue;
                    float add=0;int price=0;
                    for(int z=p.level;z<p.ability.maxLevel&&z<p.ability.prices.Length;z++){
                        int fee=p.ability.prices[z];
                        if(fee<=0)break;
                        price+=fee;if(w+price>budget)break;
                        float increment=z==0?p.value-opportunity:p.value*(.36f+.10f/Math.Max(1,z));
                        increment+=Evidence.Power(p.ability.name,z+1)-Evidence.Power(p.ability.name,z);
                        add+=increment-SavingsValue(s)*fee;
                        var old=table[a+frees,w+price];
                        if(old!=null&&old.gain>=prev.gain+add)continue;
                        int[] steps=(int[])prev.steps.Clone();
                        steps[i]=z-p.level+1;
                        table[a+frees,w+price]=new Allocation{gain=prev.gain+add,steps=steps};
                    }
                }
            }
            Allocation best=table[0,0];int spend=0;
            for(int a=0;a<=slots;a++)for(int y=0;y<=budget;y++){
                var p=table[a,y];if(p==null||p.gain<=best.gain)continue;
                best=p;spend=y;
            }
            if(best.gain<=0)return null;
            int next=-1;float top=float.MinValue;
            var bundle=new List<string>();
            for(int i=0;i<n;i++)if(best.steps[i]>0){
                var p=menu[i];
                bundle.Add(p.ability.name+"+"+best.steps[i]);
                float merit=p.value/(1+p.level*.4f);
                if(merit>top){next=i;top=merit;}
            }
            if(next<0)return null;
            offers.Clear();
            for(int i=0;i<n;i++){
                var p=menu[i];
                offers[i+1]=new Bid{kind="DarkPower",id=i+1,price=p.ability.price,currency="HeartQuartz",
                    value=p.value+(i==next?50:0),action="dark power "+p.ability.name,offer=p.ability.name,
                    marginal=p.value,reason=best.steps[i]>0?"planned allocation":"defer level",
                    extra="L"+p.level+" -> "+(p.level+best.steps[i])+" / "+spend+" of "+budget+" / "+String.Join(", ",bundle.ToArray())};
            }
            refreshed=-200;
            return menu[next];
        }
        static float SavingsValue(State s){return Chapter(s)<=2?1.5f:Chapter(s)==3?.8f:.02f;}
    }
}
