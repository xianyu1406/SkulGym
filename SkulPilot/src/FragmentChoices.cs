using System;
using System.Collections.Generic;
using System.Globalization;
namespace SkulGym {
    internal static partial class Pilot {
        // Prices and caps must have actually appeared in this game session.
        // Missing observations, locked machinery and saturated tracks carry
        // no invented value. On a new quote replace the old observation.
        sealed class DeviceBook {
            struct Observed {
                public int fee,remaining;
                public float current,gain;
            }
            readonly SortedDictionary<string,Observed> seen=new SortedDictionary<string,Observed>(StringComparer.Ordinal);
            public void Clear(){seen.Clear();}
            public void Observe(State s){
                if(s.stock==null||s.prices==null||s.objectNames==null)return;
                for(int i=0;i<s.objectCount;i++){
                    if(s.stock[i]==null||!s.stock[i].StartsWith("Tech|")||!s.objectNames[i].StartsWith("HealthAuxiliaryEquipment/"))continue;
                    var f=s.stock[i].Split('|');
                    if(f.Length<2)continue;
                    string key=f[1];int level,limit;float current,after;
                    if(f.Length<6||!Int32.TryParse(f[2],out level)||!Int32.TryParse(f[3],out limit)||level<0||limit<=level||
                       limit-level>64||s.prices[i]<=0||s.currency[i]!="Bone"||
                       !float.TryParse(f[4],NumberStyles.Float,CultureInfo.InvariantCulture,out current)||
                       !float.TryParse(f[5],NumberStyles.Float,CultureInfo.InvariantCulture,out after)||
                       !(after>current)||float.IsInfinity(after)||float.IsInfinity(current)){
                        seen.Remove(key);continue;
                    }
                    if(Usable(s,i)==0)continue;
                    seen[key]=new Observed{fee=s.prices[i],remaining=limit-level,current=current,gain=after-current};
                }
            }
            public BudgetFrontier Values(State s){
                var curve=new BudgetFrontier();
                if(s.tech==null||Array.IndexOf(s.tech,"HealthAuxiliaryEquipment")<0)return curve;
                foreach(var kv in seen){
                    Observed o=kv.Value;var steps=new float[o.remaining];
                    // Forecast only. Subsequent levels are priced at the last
                    // visible increment, with diminishing relative contribution.
                    for(int j=0;j<steps.Length;j++)
                        steps[j]=StepUtility(s,kv.Key,o.current+o.gain*j,o.gain,j);
                    curve.Add(o.fee,steps);
                }
                return curve;
            }
        }
        static readonly DeviceBook equipmentBook=new DeviceBook();
        static float StepUtility(State s,string type,float current,float gain,int ahead){
            bool hp=Has(type,"Health"),power=Has(type,"Damage");
            float increase=gain*ahead;
            float life=(s.hp+s.shield)/Math.Max(1,s.maxHp)+SpareLife(s);
            float attack=Math.Max(1,.5f*(s.physicalScale+s.magicScale));
            if(hp)return (float)(105*Math.Log(1+gain/Math.Max(100,s.maxHp+increase))/(.55f+life));
            if(power)return (float)(100*Math.Log(1+gain/(attack+increase)));
            double speed=EffectMath.Speed(1+current+gain)/EffectMath.Speed(1+current);
            return (float)(72*ChannelHistory.AttackShare*Math.Log(speed));
        }
        // Work on the *same* earnings scenario on each side of a purchase.
        // Different alternatives may be optimal on each side. A gain that
        // cannot be spent at a known service is valued only by the rank model.
        static float JointValue(State s,Evolutions ranks,int lower,int higher,out string proof){
            BudgetFrontier choices=equipmentBook.Values(s);
            if(choices.Choices<=1)return BoneOpportunity(s,ranks,lower,higher,out proof);
            var cache=new Dictionary<int,float>();
            Func<int,float> heads=delegate(int balance){
                float value;if(!cache.TryGetValue(balance,out value))cache[balance]=value=ranks.Solve(balance).gain;
                return value;
            };
            var before=choices.Best(lower,heads);var after=choices.Best(higher,heads);
            float current=Math.Max(0,after.utility-before.utility);float[] projected=new float[2];
            int ahead=0,limited=0,total=0;
            bool magnet=s.tech!=null&&Array.IndexOf(s.tech,"BoneParticleMagnetoscope")>=0;
            for(int h=0;h<2;h++){
                int n=0;float sum=0;
                for(int j=0;j<12;j++){
                    int amount=FutureRanks.Draw(magnet,Chapter(s),s.stage,s.path,h,j);
                    if(amount<0)continue;
                    var low=choices.Best(lower+amount,heads);var high=choices.Best(higher+amount,heads);
                    sum+=Math.Max(0,high.utility-low.utility);
                    n++;total++;
                    if(high.steps>low.steps)ahead++;
                    if(ranks.Solve(higher+amount-high.cost).spent>ranks.Solve(lower+amount-low.cost).spent)limited++;
                }
                projected[h]=n==0?current:sum/n;
            }
            proof=String.Format(CultureInfo.InvariantCulture,
                "combined bones {0}->{1} / available levels {2}->{3} / now {4:F2} next {5:F2} later {6:F2} / rank {7}/{8} levels {9}/{8}",
                lower,higher,before.steps,after.steps,current,projected[0],projected[1],limited,total,ahead);
            return .21f*current+.48f*projected[0]+.31f*projected[1];
        }
    }
}
