using System;
using System.IO;
using UnityEngine;

namespace SkulGym {
#pragma warning disable 0649
    [Serializable] internal sealed class ShardIncome {
        public int[] draw,seeds_by_bin;
    }
#pragma warning restore 0649
    // Estimate the amount of the current rank gap which will remain after
    // ordinary awakening opportunities. Do not count a future drop as cash.
    internal static class FutureRanks {
        static ShardIncome estimates;
        static readonly int[] cost={0,10,40,140};
        // Observed salvage from 209 audited development interactions.
        static readonly int[] salvage={5,11,23,44};
        public static void Load(string file){
            estimates=null;
            if(String.IsNullOrEmpty(file))return;
            var path=Path.Combine(Path.GetDirectoryName(file),"income.json");
            if(!File.Exists(path))return;
            var next=JsonUtility.FromJson<ShardIncome>(File.ReadAllText(path));
            if(next==null||next.draw==null||next.draw.Length!=768||next.seeds_by_bin==null||next.seeds_by_bin.Length!=64)
                throw new InvalidDataException("Shard income shape");
            foreach(int n in next.draw)if(n<0||n>10000)throw new InvalidDataException("Shard income amount");
            estimates=next;
        }
        internal static float Merit(int a,int b){return 15f*(Math.Max(a,b)+.55f*Math.Min(a,b));}
        internal static float Opportunity(int a,int b,int balance){
            float initial=Merit(a,b),best=initial;
            for(int u=a;u<=3;u++)for(int v=b;v<=3;v++){
                if(cost[u]+cost[v]-cost[a]-cost[b]<=balance)best=Math.Max(best,Merit(u,v));
            }
            return best-initial;
        }
        internal struct Evaluation {
            public float hold,replaceActive,replacePartner;
            public int support;
        }
        internal static int Draw(bool magnet,int chapter,int stage,int path,int horizon,int index){
            if(estimates==null||chapter<1||chapter>4||stage<0||index<0||index>=12||horizon<0||horizon>1)return -1;
            int k=(((magnet?8:0)+(chapter-1)*2+Math.Min(1,stage))*2+(path>=4||stage>=2?1:0))*2+horizon;
            return estimates.seeds_by_bin[k]>0?estimates.draw[k*12+index]:-1;
        }
        internal static Evaluation Project(bool magnet,int chapter,int stage,int path,int bones,int a,int b,int offered,bool canDismantle){
            var result=new Evaluation();
            if(estimates==null||chapter<1||chapter>4||stage<0||bones<0)return result;
            int segment=(chapter-1)*2+Math.Min(1,stage);
            int at=(((magnet?8:0)+segment)*2+(path>=4||stage>=2?1:0))*2;
            int intact=bones+(canDismantle?salvage[offered]:0);
            // A replacement puts the old head on the floor. Count its fragments
            // only in the projection, subject to actually collecting them later.
            for(int h=0;h<2;h++){
                int k=at+h;
                int seeds=estimates.seeds_by_bin[k];
                result.support=Math.Max(result.support,seeds);
                float weight=(h==0?.32f:.34f)*Math.Min(1f,seeds/8f)/12f;
                for(int i=0;i<12;i++){
                    int gain=estimates.draw[k*12+i];
                    result.hold+=weight*Opportunity(a,b,intact+gain);
                    result.replaceActive+=weight*Opportunity(offered,b,bones+salvage[a]+gain);
                    result.replacePartner+=weight*Opportunity(a,offered,bones+salvage[b]+gain);
                }
            }
            return result;
        }
    }
}
