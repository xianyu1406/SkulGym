using System;
using System.IO;
using System.Linq;
using System.Globalization;
using System.Web.Script.Serialization;

namespace SkulGym {
    internal static partial class Pilot {
        // Forecast only. Assume that the current run has space and enough currency.
        // Never consult, create or mutate a game, inventory or account.
        public static void QuoteChecks(string[] args){
            var js=new JavaScriptSerializer();
            Environment.SetEnvironmentVariable("PILOT_POOL",args[0]);
            Environment.SetEnvironmentVariable("PILOT_SKIP_GEAR","");
            LoadPool();Evidence.Start(args[1]);Consequences.Clear();
            var s=new State{unlocked=new string[0],inscriptions=File.ReadAllLines(args[2])};
            SnapshotStats(s);
            foreach(string line in File.ReadLines(args[3])){
                string[] f=line.Split('\t');
                string id=f[1].Split('|')[1];
                float ratio=float.Parse(f[3],CultureInfo.InvariantCulture);
                if(ratio<=0||ratio>1)throw new InvalidDataException("sustain");
                string text=ratio<1?"HP drains above "+(100*ratio).ToString("F2",CultureInfo.InvariantCulture)+"%.":"";
                Consequences.Register(id,text,int.Parse(f[2]));
                if(Math.Abs(Consequences.Fraction(id)-ratio)>.0005 || Consequences.Roll(id)!=int.Parse(f[2]))
                    throw new InvalidDataException("effect metadata");
            }
            foreach(string line in File.ReadLines(args[3])){
                string[] f=line.Split('\t');int price=int.Parse(f[0]);
                string[] fields=f[1].Split('|');
                Bid b=new Bid{price=price,offer=f[1]};s.darkQuartz=price+20;
                bool allowed=AllowUnlock(s,fields,b);
                string reason=b.reason;
                PoolVerdict res=decisions[b.offer];
                s.darkQuartz=price+19;
                if(AllowUnlock(s,fields,b))throw new InvalidDataException("reserve");
                s.darkQuartz=price+10000;
                blockedUnlocks.Add(fields[1].ToUpperInvariant());
                if(AllowUnlock(s,fields,b))throw new InvalidDataException("exclude");
                blockedUnlocks.Clear();
                s.unlocked=new[]{fields[0]+"|"+fields[1]};
                if(AllowUnlock(s,fields,b))throw new InvalidDataException("repeated");
                s.unlocked=new string[0];
                Console.WriteLine(js.Serialize(new{item=fields[1],price=price,allowed=allowed,reason=reason,
                   n=res.contexts,tier=res.competitors,adjusted=res.lower,expected=res.mean,positive=res.coverage,alternative=res.advantage}));
            }
        }
    }
    class PoolProjection {public static void Main(string[] args){Pilot.QuoteChecks(args);}}
}
