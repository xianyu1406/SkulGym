using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEngine;

namespace SkulGym {
#pragma warning disable 0649
    [Serializable] internal sealed class GraveRewards {
        public int version;
        public int[] draws;
    }
#pragma warning restore 0649
    internal static partial class Pilot {
        static GraveRewards rewards;
        static void LoadRewards(){
            string path=Environment.GetEnvironmentVariable("PILOT_PROGRESS");
            rewards=null;
            if(String.IsNullOrEmpty(path))return;
            rewards=JsonUtility.FromJson<GraveRewards>(File.ReadAllText(path));
            if(rewards==null||rewards.version!=1||rewards.draws==null||rewards.draws.Length!=48)throw new InvalidDataException("Grave data shape");
        }
        // Enumerate every allocation of fragments to the two equipped heads. A fraction of the
        // next upgrade's utility is credited for carrying a partial balance to the next encounter.
        internal sealed class Evolutions {
            struct Tier {public int fee;public float strength;}
            public struct Result {public int first,second,spent,shortfall; public float gain,reserved;}
            readonly static string[] ranks={"Common","Rare","Unique","Legendary"};
            static readonly int[] future={10,30,100};
            Tier[] primary,partner;float carry;
            string a,b;
            static Tier[] Steps(State s,string name,string rank,string abilities,int cost){
                int current=Grade(rank);
                if(name=="Skul"||String.IsNullOrEmpty(name)||cost<=0)current=3;
                var states=new Tier[4-current];int subtotal=0;
                for(int level=current;level<=3;level++){
                    if(level>current)subtotal+=level==current+1?cost:future[level-1];
                    float v=String.IsNullOrEmpty(name)?0:SkullValue(name,level==current?rank:ranks[level],abilities,s);
                    if(current<2&&level>=2)v+=8;
                    states[level-current]=new Tier{fee=subtotal,strength=v};
                }
                return states;
            }
            public Evolutions(State s){
                a=s.skull??"";b=s.nextSkull??"";
                carry=Chapter(s)>=4&&s.stage>0?.12f:.54f;
                primary=Steps(s,a,s.rank,s.skill1+" "+s.skill2,s.awakenCost);
                partner=Steps(s,b,s.otherRank,s.otherSkills,s.otherCost);
            }
            static float Together(Tier x,Tier y){
                return Math.Max(x.strength,y.strength)+.68f*Math.Min(x.strength,y.strength);
            }
            internal Result Solve(int cash){
                float initial=Together(primary[0],partner[0]);
                Result best=new Result();
                for(int i=0;i<primary.Length;i++)for(int j=0;j<partner.Length;j++){
                    Tier x=primary[i],y=partner[j];
                    int price=x.fee+y.fee;if(price>cash)continue;
                    float now=Together(x,y),extra=0;int need=0;
                    if(i+1<primary.Length){
                        int ask=primary[i+1].fee-x.fee;
                        extra=carry*(Together(primary[i+1],y)-now)*Math.Min(1,(cash-price)/(float)ask);
                        need=Math.Max(0,ask-cash+price);
                    }
                    if(j+1<partner.Length){
                        int ask=partner[j+1].fee-y.fee;
                        float right=carry*(Together(x,partner[j+1])-now)*Math.Min(1,(cash-price)/(float)ask);
                        if(right>extra || (right==extra&&(need==0||ask-cash+price<need))){
                            extra=right;need=Math.Max(0,ask-cash+price);
                        }
                    }
                    float result=now-initial+extra;
                    if(result<best.gain-.0001f || Math.Abs(result-best.gain)<.0001f&&best.spent!=0&&price>best.spent)continue;
                    if(Math.Abs(result-best.gain)<.0001f&&best.spent==price && (String.CompareOrdinal(a,b)<0?i<best.first:j<best.second))continue;
                    best=new Result{first=i,second=j,gain=result,spent=price,reserved=extra,shortfall=need};
                }
                return best;
            }
            internal int Reserve(int balance,bool finalVisit){
                Result plan=Solve(balance);
                if(finalVisit)return plan.spent;
                int next=int.MaxValue;
                if(plan.first+1<primary.Length)next=Math.Min(next,primary[plan.first+1].fee-primary[plan.first].fee);
                if(plan.second+1<partner.Length)next=Math.Min(next,partner[plan.second+1].fee-partner[plan.second].fee);
                return next==int.MaxValue?plan.spent:Math.Min(balance,plan.spent+next);
            }
            internal bool OtherFirst(Result best){
                if(best.second==0)return false;if(best.first==0)return true;
                float x=Together(primary[1],partner[0]),y=Together(primary[0],partner[1]);
                return y>x+.001f || (Math.Abs(y-x)<.001f&&String.CompareOrdinal(a,b)>0);
            }
            internal float Marginal(State s,out string evidence){
                Result orig=Solve(s.bones);float mean=0;int gain=0;
                for(int j=0;j<12;j++){
                    int slot=Math.Min(3,Math.Max(0,Chapter(s)-1))*12+j;
                    int sample=rewards==null?7:rewards.draws[slot];
                    Result offer=Solve(s.bones+sample);
                    mean+=offer.gain-orig.gain;
                    if(offer.spent>orig.spent)gain++;
                }
                mean=Math.Max(0,mean/12);
                evidence=String.Format(CultureInfo.InvariantCulture,"planned {0} / next shortfall {1} / unlock {2}/12 / EV {3:F2}",orig.spent,orig.shortfall,gain,mean);
                return mean;
            }
        }
        static float PairReliability(State s){
            if(s.difficulty<0 || Chapter(s)!=1)return 0;
            // Early evidence was calibrated on the scale of the actual opening optimizer.
            // Decay as more run-specific results and equipment become available.
            float progress=Math.Min(1f,(s.items.Length+s.room*.33f)/15f);
            return (1f-.42f*progress)/.34f;
        }
    }
}
