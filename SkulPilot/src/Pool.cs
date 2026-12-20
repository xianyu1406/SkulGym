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
        static void LoadPool(){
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
            if(blockedUnlocks.Contains(data[1])||blockedUnlocks.Contains("*")){offer.reason="player exclusion";return false;}
            if(Array.IndexOf(s.unlocked,data[0]+"|"+data[1])>=0){offer.reason="already unlocked";return false;}
            Roster(s.unlocked);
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
