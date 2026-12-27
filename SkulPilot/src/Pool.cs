using System;
using System.IO;
using System.Globalization;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
namespace SkulGym {
#pragma warning disable 0649
    [Serializable] internal class ReferencePool {
        public int version;
        public string[] builds,offers,conditional,stat_ids;
        public float[] stat_scores;
        public int[] spent_revive;
    }
#pragma warning restore 0649
    internal static partial class Pilot {
        internal class PoolVerdict {
            public double mean,lower,advantage,coverage;
            public int contexts,competitors;
            public string rest;
        }
        static Dictionary<string,PoolVerdict> decisions=new Dictionary<string,PoolVerdict>();
        static HashSet<string> blockedUnlocks=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        static ReferencePool reference;
        static string lastRoster;
        static HashSet<string> pending=new HashSet<string>(StringComparer.Ordinal);
        // Counterfactual builds cannot refer to the current player's stat
        // object. The table predicts only the visible flat stat component for
        // the corresponding reference row. Live decisions use their own stats.
        static readonly Dictionary<string,int> statIndex=new Dictionary<string,int>(StringComparer.Ordinal);
        static float HistoricalBonus(string id,int sample){
            int at;
            if(sample<0||id==null||!statIndex.TryGetValue(id,out at))return 0;
            return reference.stat_scores[sample*statIndex.Count+at];
        }
#pragma warning disable 0649
        [Serializable] internal class CollectionPlan {
            public string policy;
            public string[] names,target;
            public int[] visits;
            public int reserve,rounds,average,remaining;
            public bool fromState,collectionOnly;
            public int eligible;
            public float preference;
            public string[] required;
        }
#pragma warning restore 0649
        static CollectionPlan acquisitionPlan;
        static void ReadCollection(){
            acquisitionPlan=null;
            string value=Environment.GetEnvironmentVariable("PILOT_COLLECTION");
            if(String.IsNullOrEmpty(value))return;
            acquisitionPlan=JsonUtility.FromJson<CollectionPlan>(value);
            if(acquisitionPlan==null||acquisitionPlan.names==null||acquisitionPlan.visits==null||acquisitionPlan.visits.Length!=acquisitionPlan.names.Length||
               acquisitionPlan.target==null || acquisitionPlan.reserve<0||acquisitionPlan.average<0||acquisitionPlan.rounds<0||acquisitionPlan.remaining<0)
                throw new InvalidDataException("Collection history");
            var p=acquisitionPlan;
            if(p.fromState&&(p.required==null||p.eligible<p.required.Length||p.required.Length!=p.remaining||
                p.preference<=0||p.rounds!=0||p.names.Length!=0||p.visits.Length!=0||p.average!=0))
                throw new InvalidDataException("State based objectives");
        }
        static bool Accumulating(){return acquisitionPlan!=null&&(acquisitionPlan.policy=="collect"||acquisitionPlan.policy=="targets");}
        static bool InScope(string name){
            if(acquisitionPlan==null)return true;
            return acquisitionPlan.policy!="hold" && (acquisitionPlan.policy!="targets"||Array.IndexOf(acquisitionPlan.target,name)>=0);
        }
        // Scheduling is separate from the kit delta. Declining a particular offer
        // preserves a decision for a later run, at the cost of expected waiting.
        internal static float Priority(float now,float robust,float better,float share,int cost,int wallet,int reserve,
                                       int attempts,int observed,int remaining,int income,bool named,bool evidence,out string detail){
            // Renewal estimate with a mild prior to avoid an infinite wait for a newly observed type.
            float chance=(observed+1f)/(attempts+4f);
            float wait=(1-Math.Min(.95f,chance))/Math.Max(.04f,chance);
            float liquidity=(wallet-reserve)/(float)Math.Max(150,Math.Max(income,1));
            float fraction=cost/(float)Math.Max(1,wallet-reserve);
            float expense=(float)Math.Log(1+Math.Max(0,fraction))*24+cost*7f/Math.Max(500,income);
            float urgency=(float)Math.Log(1+wait)*4+14f/(float)Math.Sqrt(Math.Max(1,remaining));
            // Repeated deferrals and progress increase the cost of waiting.
            float postponed=6*(float)Math.Sqrt(observed)+Math.Min(36,attempts*.65f);
            float option=evidence?Math.Max(-22,Math.Min(18,robust+.16f*better+8*(share-.5f))):-7;
            float live=Math.Max(-30,Math.Min(24,.21f*now));
            float value=option+live+urgency+postponed-expense+(named?6:0)-9/(1+Math.Max(0,liquidity))-6;
            detail=String.Format(CultureInfo.InvariantCulture,"priority={0:F2} live={1:F2} future={2:F2} wait={3:F2} deferred={4:F2} expense={5:F2} reserve={6} seen={7}",value,live,option,wait,postponed,expense,reserve,observed);
            return value;
        }

        static void LoadPool(){
            ReadCollection();
            var path=Environment.GetEnvironmentVariable("PILOT_POOL");
            reference=null;lastRoster=null;pending.Clear();decisions.Clear();blockedUnlocks.Clear();
            if(!String.IsNullOrEmpty(path))reference=JsonUtility.FromJson<ReferencePool>(File.ReadAllText(path));
            statIndex.Clear();
            if(reference!=null&&reference.stat_ids!=null&&reference.stat_ids.Length>0){
                if(reference.stat_scores==null||reference.stat_scores.Length!=reference.stat_ids.Length*reference.builds.Length||
                   reference.spent_revive==null||reference.spent_revive.Length!=reference.builds.Length)
                    throw new InvalidDataException("Appraisal context shape");
                foreach(float x in reference.stat_scores)if(!(x>=-74f&&x<=74f))throw new InvalidDataException("Appraisal range");
                foreach(string key in reference.stat_ids)statIndex.Add(key,statIndex.Count);
            }
            string deny=Environment.GetEnvironmentVariable("PILOT_SKIP_GEAR")??"";
            foreach(string term in deny.Split(','))if(term.Trim()!="")blockedUnlocks.Add(term.Trim());
        }
        // Add newly earned items to the comparison pool. Different rolls of
        // an item share that item's total weight. Recompute cached offers after
        // the player actually advances the independent collection.
        static void Roster(string[] unlocked){
            if(reference==null||reference.conditional==null)return;
            string key=String.Join("\t",unlocked??new string[0]);
            if(lastRoster==key)return;
            pending.Clear();decisions.Clear();lastRoster=key;
            foreach(string id in reference.conditional){
                if(unlocked==null||Array.IndexOf(unlocked,"Item|"+id)<0)pending.Add(id);
            }
        }
        // Replace a single same-tier draw among 3 choices, averaging over the observed build distribution.
        // Analytic expectation over the two other draws (weighted empirical CDF), no lookahead at the game RNG.
        static PoolVerdict AssessPool(string[] gear){
            var outer=withinPrice;
            withinPrice=new TextMemo();
            try{return AssessOriginal(gear);}
            finally{withinPrice=outer;}
        }
        static PoolVerdict AssessOriginal(string[] gear){
            var r=new PoolVerdict{rest="no comparable offers"};
            if(reference==null||gear.Length<5||gear[0]!="Item")return r;
            var choices=new List<KeyValuePair<string[],int>>();
            int total=0;
            foreach(string entry in reference.offers){
                string[] parts=entry.Split('\t');string[] row=parts[1].Split('|');
                if(row[3]!=gear[4] || row[0]==gear[1] || pending.Contains(row[0]))continue;
                int n=int.Parse(parts[0]);total+=n;
                choices.Add(new KeyValuePair<string[],int>(row,n));
            }
            r.competitors=choices.Count;
            if(total==0||r.competitors<5)return r;
            var variants=Futures(gear);
            if(variants.Count==0)return r;
            double sum=0,sum2=0,edgeSum=0,coverage=0;
            int sample=-1;
            foreach(string record in reference.builds){
                sample++;
                var f=record.Split('\t');
                if(f.Length<7||f.Length>15)continue;
                string[] slots=new string[9];Array.Copy(f,6,slots,0,f.Length-6);
                if(slots.Any(q=>q!=null&&q.StartsWith(gear[1]+"|")))continue;
                State virtualBuild=new State{skull=f[0],nextSkull=f[1],rank=f[2],otherRank=f[3],chapter="Chapter"+f[4],difficulty=int.Parse(f[5]),slots=slots,items=new string[f.Length-6],hasEssence=true};
                if(statIndex.Count!=0)virtualBuild.revives=reference.spent_revive[sample];
                var kit=new Kit(virtualBuild,false,sample);
                int ix;
                var dist=new List<KeyValuePair<float,int>>();
                double expected=0;
                foreach(var row in choices){
                    var other=new Piece(row.Key,0,kit.m,virtualBuild,sample);
                    var g=Math.Max(0,kit.Gain(other,out ix));expected+=g*row.Value;
                    dist.Add(new KeyValuePair<float,int>(g,row.Value));
                }
                dist.Sort((a,b)=>a.Key.CompareTo(b.Key));
                double oldMax=0,cdf=0;
                double[] two=new double[dist.Count];
                for(int j=0;j<dist.Count;j++){
                    var p=dist[j];double next=cdf+(double)p.Value/total;
                    oldMax+=(next*next*next-cdf*cdf*cdf)*p.Key;
                    two[j]=next*next-cdf*cdf;cdf=next;
                }
                int count=Math.Min(48,variants.Count);
                double meanDelta=0;
                for(int j=0;j<count;j++){
                    int choice=(int)(((long)j*variants.Count/count + r.contexts*17)%variants.Count);
                    var candidate=new Piece(variants[choice],1,kit.m,virtualBuild,sample);
                    double gain=Math.Max(0,kit.Gain(candidate,out ix)),newMax=0;
                    for(int u=0;u<dist.Count;u++)newMax+=two[u]*Math.Max(dist[u].Key,gain);
                    double delta=newMax-oldMax;
                    sum+=delta/count;sum2+=(delta*delta)/count;edgeSum+=(gain-expected/total)/count;
                    meanDelta+=delta/count;
                }
                if(meanDelta>0)coverage++;
                r.contexts++;
            }
            if(r.contexts<12)return r;
            r.mean=sum/r.contexts;r.coverage=coverage/r.contexts;r.advantage=edgeSum/r.contexts;
            double sd=Math.Sqrt(Math.Max(0,sum2/r.contexts-r.mean*r.mean));
            // Conservative spread penalty. Overlapping historical builds are not independent trials.
            r.lower=r.mean-.35*sd;
            r.rest=String.Format(CultureInfo.InvariantCulture,"n={0} tier={1} pool_delta={2:F2} robust={3:F2} positive={4:F2} single_delta={5:F2}",r.contexts,r.competitors,r.mean,r.lower,r.coverage,r.advantage);
            if(variants.Count>1)r.rest+=" variants="+variants.Count;
            if(Consequences.Fraction(gear[1])<1)r.rest+=" sustain="+Consequences.Fraction(gear[1]).ToString("F2",CultureInfo.InvariantCulture);
            return r;
        }
        static bool AllowUnlock(State s,string[] data,Bid offer){
            offer.extra="permanent decision";
            if(data.Length<5||reference==null){offer.reason="unlock off";return false;}
            if(!InScope(data[1])){offer.reason="outside collection plan";return false;}
            if(blockedUnlocks.Contains(data[1])||blockedUnlocks.Contains("*")){offer.reason="player exclusion";return false;}
            if(Array.IndexOf(s.unlocked,data[0]+"|"+data[1])>=0){offer.reason="already unlocked";return false;}
            Roster(s.unlocked);
            if(Accumulating()){
                if(acquisitionPlan.fromState&&Array.IndexOf(acquisitionPlan.required,data[0]+"|"+data[1])<0){offer.reason="outside legal target set";return false;}
                int held=acquisitionPlan.fromState?acquisitionPlan.reserve:Math.Max(20,acquisitionPlan.reserve);
                if(offer.price<=0||s.darkQuartz-held<offer.price){offer.reason="reserve progression";return false;}
                return true;
            }
            PoolVerdict r;
            if(!decisions.TryGetValue(offer.offer,out r))decisions[offer.offer]=r=AssessPool(data);
            offer.extra=r.rest;
            if(r.contexts<12){offer.reason="defer: sparse evidence";return false;}
            if(s.darkQuartz<offer.price+20){offer.reason="reserve next loadout";return false;}
            double pressure=1.5+Math.Min(4,offer.price/900.0);
            if(r.lower<pressure||r.coverage<.6||r.advantage<10){
                offer.reason="protect future pool";return false;
            }
            offer.reason="long horizon";return true;
        }
    }
}
