using System;
using System.IO;
using System.IO.Compression;
using System.Collections.Generic;
using UnityEngine;
namespace SkulGym {
    public sealed partial class State {
        public float risk,leftRisk,rightRisk;
        public int riskChecks,riskInputs,pathsTested,pathsChosen,pathsLanded;
        public string policyAction;
    }
    internal static partial class Pilot {
        internal static bool End;
        internal static string Why="";
        static StreamWriter trace;
        static BinaryWriter tape;
        static int prevRoom,priorTrace;
        static float prevHp,prevShield;
        static int prevKills,previousGold,previousDark,previousBones,previousQ,lastTradeKey;
        static string prevInventory,prevMap;
        static readonly string folder=Environment.GetEnvironmentVariable("PILOT_LOG");
        internal static void Reset(){
            riskCount=learnedActions=0;escapes.Reset();recovery.Reset();steering.Reset();Performance.Clear();Exchange.Clear();Consequences.Clear();LoadPool();LoadRewards();FutureRanks.Load(Environment.GetEnvironmentVariable("PILOT_PROGRESS"));OpeningEvidence.Load();
            string model=Environment.GetEnvironmentVariable("PILOT_RISK");
            Residual.Load(Environment.GetEnvironmentVariable("PILOT_ADAPT"));
            timeline.Start(Environment.GetEnvironmentVariable("PILOT_ADAPT"));
            recentHits.Begin(Environment.GetEnvironmentVariable("PILOT_ADAPT"));
            timing.Begin(Environment.GetEnvironmentVariable("PILOT_ANTICIPATION"));
            rhythm.Load(Environment.GetEnvironmentVariable("PILOT_ANTICIPATION"));
            fields.Begin(Environment.GetEnvironmentVariable("PILOT_ANTICIPATION"));volley.Reset();Persistence.Load(Environment.GetEnvironmentVariable("PILOT_ANTICIPATION"));
            Evidence.Start(Environment.GetEnvironmentVariable("PILOT_LOADOUT"));
            skills.Load(Environment.GetEnvironmentVariable("PILOT_LOADOUT"));
            outlook.Load(Environment.GetEnvironmentVariable("PILOT_MARKET"));
            Risk.model=null;Risk.enabled=Environment.GetEnvironmentVariable("RISK_USE")=="yes";
            if(!String.IsNullOrEmpty(model)){
                Risk.model=JsonUtility.FromJson<RiskNetwork>(File.ReadAllText(model));
                if(Risk.model==null || !Risk.model.Ready())throw new InvalidDataException("Risk model mismatch");
            }
            End=false;Why="";Close();prevRoom=-1;prevMap="";prevInventory="";}
        internal static void Flush(){if(experience!=null)experience.Flush();if(trace!=null)trace.Flush();if(tape!=null)tape.Flush();}
        internal static void Report(State s){s.riskChecks=riskCount;s.riskInputs=learnedActions;s.pathsTested=nav.proposals;s.pathsChosen=nav.plans;s.pathsLanded=nav.touchdowns;s.defensePlans=escapes.plans;s.defenseMoves=escapes.moves;s.anticipationActions=timing.actions;s.conservedActions=recovery.conserved;s.observedLocks=recovery.count;s.meals=confirmedMeals;s.counters=openings;s.refunds=returned;s.rhythmDodges=rhythm.dodges;s.steerRequests=steering.requests;s.steerSuccess=steering.completed;s.dashSamples=steering.samples;s.fieldPlans=fields.plans;s.fieldFrames=fields.frames;s.impactPlans=volley.plans;s.impactSteps=volley.steps;s.observedWaves=Persistence.observed;s.extendedWaves=Persistence.extended;s.sequencePredictions=timeline.count;s.skillWindows=skills.windows;s.skillChoices=skills.chosen;s.priorityChanges=skills.changed;s.repeatedContacts=recentHits.repeats;s.repositions=recentHits.moves;}
        internal static void Close(){TelegraphLog.Close();if(motionLog!=null){motionLog.Dispose();motionLog=null;}if(experience!=null){experience.Dispose();experience=null;}if(trace!=null)trace.Dispose();if(tape!=null)tape.Dispose();trace=null;tape=null;}
        internal static void Record(State s,int key){
            if(String.IsNullOrEmpty(folder))return;
            if(trace==null){
                // Stream before the run ends so long episodes never need an uncompressed
                // copy of hundreds of megabytes. The reader rechecks the gzip footer.
                Stream raw=File.Open(Path.Combine(folder,"states.jsonl.gz"),FileMode.CreateNew,FileAccess.Write,FileShare.Read);
                trace=new StreamWriter(new GZipStream(raw,CompressionMode.Compress),new System.Text.UTF8Encoding(false),16384);
                tape=new BinaryWriter(File.Open(Path.Combine(folder,"actions.bin"),FileMode.Create,FileAccess.Write,FileShare.Read));
            }
            tape.Write(key);Experience(s,key);ResearchMotion(s,key);TelegraphLog.Frame(s,folder);
            string items=String.Join(",",s.items??new string[0])+"/"+s.skull+"/"+s.essence;
            if((key&(Use|OK))!=0)lastTradeKey=s.frame;
            bool paid=previousGold!=s.gold||previousDark!=s.darkQuartz||previousBones!=s.bones||previousQ!=s.quartz;
            if((key&Use)!=0&&(priorTrace&Use)==0||s.frame-lastTradeKey<120&&paid||s.policyAction!=null||(t-idle>600 && t-idle<2300 && t%4==0)||s.hits!=null || s.deaths!=null || s.frame%60==0||prevRoom!=s.room||prevMap!=s.map||prevHp!=s.hp||prevShield!=s.shield||prevKills!=s.kills||items!=prevInventory||s.segments!=null||End){
                s.why=Why;s.riskChecks=riskCount;s.riskInputs=learnedActions;
                trace.WriteLine(JsonUtility.ToJson(s));
            }
            priorTrace=key;previousGold=s.gold;previousDark=s.darkQuartz;previousBones=s.bones;previousQ=s.quartz;
            prevRoom=s.room;prevMap=s.map;prevHp=s.hp;prevShield=s.shield;prevKills=s.kills;prevInventory=items;
        }
    }
}
