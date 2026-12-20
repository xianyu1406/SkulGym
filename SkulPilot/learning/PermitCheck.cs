using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Web.Script.Serialization;
namespace SkulGym {
    internal static partial class Pilot {
        public static void MeasurePermits(string[] args){
            var js=new JavaScriptSerializer();
            Environment.SetEnvironmentVariable("PILOT_POOL",args[0]);
            LoadPool();Evidence.Start(args[1]);
            var s=new State{unlocked=new string[0],inscriptions=File.ReadAllLines(args[2])};
            SnapshotStats(s);
            foreach(string row in File.ReadLines(args[3])){
                string[] pair=row.Split('\t');int ask=int.Parse(pair[0]);
                string[] fields=pair[1].Split('|');
                Bid q=new Bid{price=ask,offer=pair[1]};
                s.darkQuartz=ask+1500;
                bool allow=AllowUnlock(s,fields,q);
                string txt=q.extra,reason=q.reason;
                s.darkQuartz=ask+19;
                if(AllowUnlock(s,fields,q))throw new InvalidDataException("reserve");
                s.darkQuartz=ask+2000;
                blockedUnlocks.Add(fields[1]);
                if(AllowUnlock(s,fields,q))throw new InvalidDataException("exclusion");
                blockedUnlocks.Remove(fields[1]);
                s.unlocked=new[]{fields[0]+"|"+fields[1]};
                if(AllowUnlock(s,fields,q))throw new InvalidDataException("duplicate");
                s.unlocked=new string[0];
                Console.WriteLine(js.Serialize(new{item=fields[1],price=ask,allowed=allow,estimate=txt,reason=reason}));
            }
        }
    }
    class GateChecks {public static void Main(string[] args){Pilot.MeasurePermits(args);}}
}
