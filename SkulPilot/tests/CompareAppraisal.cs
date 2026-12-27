// Use only the offline snapshots supplied with the repository.
#if MEASURE_APPRAISAL
using System;
using System.IO;
using System.Diagnostics;
using System.Globalization;
using System.Collections.Generic;
namespace SkulGym {
    internal static partial class Pilot {
        static string Bits(PoolVerdict a){
            return String.Join(",",a.contexts,a.competitors,
              BitConverter.DoubleToInt64Bits(a.mean),BitConverter.DoubleToInt64Bits(a.lower),
              BitConverter.DoubleToInt64Bits(a.advantage),BitConverter.DoubleToInt64Bits(a.coverage),
              Convert.ToBase64String(System.Text.Encoding.UTF8.GetBytes(a.rest??"")));
        }
        static void Benchmark(string row,int index,bool reverse){
            var data=row.Split('|');verifiedHits=0;
            var reference=Bits(AssessOriginal(data));auditMemo=true;
            try{
                if(Bits(AssessPool(data))!=reference||withinPrice!=null)
                    throw new Exception("mismatch in audited call");
            }finally{auditMemo=false;}
            int run=0;
            foreach(bool use in new[]{reverse,!reverse,!reverse,reverse}){
                int start=GC.CollectionCount(0);
                long begin=Stopwatch.GetTimestamp();
                var verdict=use?AssessPool(data):AssessOriginal(data);
                long end=Stopwatch.GetTimestamp();
                if(Bits(verdict)!=reference||withinPrice!=null)throw new Exception("score change");
                Console.WriteLine(String.Join("\t",index,run++,use?"shared":"reference",end-begin,
                    Stopwatch.Frequency,GC.CollectionCount(0)-start,verifiedHits,reference));
            }
        }
        internal static void AppraisalTest(string[] args){
            Environment.SetEnvironmentVariable("PILOT_POOL",args[0]);
            LoadPool();Evidence.Start(args[1]);
            var s=new State{unlocked=new string[0],inscriptions=File.ReadAllLines(args[2])};
            SnapshotStats(s);Roster(s.unlocked);
            var seen=new HashSet<string>(StringComparer.Ordinal);
            foreach(string row in File.ReadLines(args[3])){
                string gear=row.Split('\t')[1];
                if(seen.Add(gear))Benchmark(gear,seen.Count-1,(seen.Count&1)==0);
            }
        }
    }
    class CompareAppraisal {
        public static void Main(string[] args){
            CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
            Pilot.AppraisalTest(args);
        }
    }
}
#endif
