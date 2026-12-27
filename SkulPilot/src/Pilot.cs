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
        static readonly bool evidenceOnly=Environment.GetEnvironmentVariable("PILOT_EVIDENCE_ONLY")=="yes";
        static StreamWriter trace;
        static BinaryWriter tape;
        static int prevRoom,priorTrace,previousFreed=-1,previousService=-1;
        static int pastClues,pastHidden;
        static bool pastDoor,pastSeen,pastEmperor;
        static float prevHp,prevShield;
        static int prevKills,previousGold,previousDark,previousBones,previousQ,lastTradeKey;
        static string prevInventory,prevMap;
        static readonly string folder=Environment.GetEnvironmentVariable("PILOT_LOG");
        internal static void Reset(){
            ArbitrationTrace.Reset();BoundaryStudy.Begin();
            Components.Clear();equipmentBook.Clear();ResetDevices();estimatedContact.Reset();darkAt=kingAt=-1;LearnPlan();
            verticalRange.Init();contact.Reset();cluesPath.Clear();collection.Reset();riskCount=learnedActions=0;escapes.Reset();recovery.Reset();steering.Reset();Performance.Clear();Exchange.Clear();Consequences.Clear();LoadPool();LoadRewards();FutureRanks.Load(Environment.GetEnvironmentVariable("PILOT_PROGRESS"));OpeningEvidence.Load();
            Walk.forecast=null;
            string traceModel=Environment.GetEnvironmentVariable("PILOT_TRANSIT");
            if(Components.Neural&&!String.IsNullOrEmpty(traceModel)){
                Walk.forecast=JsonUtility.FromJson<TransitModel>(File.ReadAllText(traceModel));
                Walk.forecast.Check();
            }
            string approachModel=Environment.GetEnvironmentVariable("PILOT_STRESS");
            projections=null;
            if(!String.IsNullOrEmpty(approachModel)){
                projections=JsonUtility.FromJson<PressureBudget>(File.ReadAllText(approachModel));projections.Check();
            }
            string model=Environment.GetEnvironmentVariable("PILOT_RISK");
            Residual.Load(Environment.GetEnvironmentVariable("PILOT_ADAPT"));
            timeline.Start(Components.Neural&&Components.Clock?Environment.GetEnvironmentVariable("PILOT_ADAPT"):null);
            recentHits.Begin(Environment.GetEnvironmentVariable("PILOT_ADAPT"));
            timing.Begin(Environment.GetEnvironmentVariable("PILOT_ANTICIPATION"));
            rhythm.Load(Environment.GetEnvironmentVariable("PILOT_ANTICIPATION"));
            fields.Begin(Environment.GetEnvironmentVariable("PILOT_ANTICIPATION"));volley.Reset();Persistence.Load(Environment.GetEnvironmentVariable("PILOT_ANTICIPATION"));
            Evidence.Start(Environment.GetEnvironmentVariable("PILOT_LOADOUT"));
            skills.Load(Environment.GetEnvironmentVariable("PILOT_LOADOUT"));
            outlook.Load(Environment.GetEnvironmentVariable("PILOT_MARKET"));ReadLiquidity(Environment.GetEnvironmentVariable("PILOT_MARKET"));
            Risk.model=null;Risk.enabled=Components.Neural&&Environment.GetEnvironmentVariable("RISK_USE")=="yes";
            if(Components.Neural&&!String.IsNullOrEmpty(model)){
                Risk.model=JsonUtility.FromJson<RiskNetwork>(File.ReadAllText(model));
                if(Risk.model==null || !Risk.model.Ready())throw new InvalidDataException("Risk model mismatch");
            }
            End=false;Why="";Close();Walk.Paths.Begin(folder);prevRoom=-1;prevMap="";prevInventory="";}
        internal static void Flush(){if(experience!=null)experience.Flush();if(trace!=null)trace.Flush();if(tape!=null)tape.Flush();}
        static readonly ContactEstimate estimatedContact=new ContactEstimate();
        internal static void Report(State s){Components.Report(s);s.contactChecks=estimatedContact.trials;s.contactMoves=estimatedContact.shifts;s.contactRecoveries=estimatedContact.recovered;s.machinesRequested=devicePressed;s.machinesConfirmed=deviceDone;s.darkDefeatFrame=darkAt;s.emperorDefeatFrame=kingAt;s.optionalEngagements=pickupTime.optional;s.fieldUses=pickupTime.uses;s.rewardWaits=pickupTime.waits;s.skippedPursuits=pickupTime.ignored;timeline.TimingReport(s);ReportSales(s);verticalRange.Report(s);s.obstructionTrials=contact.trials;s.alignedAgain=contact.changes;s.obstructionResponses=contact.responses;s.riskChecks=riskCount;s.riskInputs=learnedActions;s.pathsTested=nav.proposals;s.pathsChosen=nav.plans;s.pathsLanded=nav.touchdowns;s.defensePlans=escapes.plans;s.defenseMoves=escapes.moves;s.anticipationActions=timing.actions;s.conservedActions=recovery.conserved;s.observedLocks=recovery.count;s.meals=confirmedMeals;s.counters=openings;s.refunds=returned;s.rhythmDodges=rhythm.dodges;s.steerRequests=steering.requests;s.steerSuccess=steering.completed;s.dashSamples=steering.samples;s.fieldPlans=fields.plans;s.fieldFrames=fields.frames;s.impactPlans=volley.plans;s.impactSteps=volley.steps;s.observedWaves=Persistence.observed;s.extendedWaves=Persistence.extended;s.sequencePredictions=timeline.count;s.guardOpportunities=timeline.Evaluated();s.guardChoices=timeline.Attempted();s.guardResponses=timeline.Responded();s.skillWindows=skills.windows;s.skillChoices=skills.chosen;s.priorityChanges=skills.changed;s.repeatedContacts=recentHits.repeats;s.repositions=recentHits.moves;}
        internal static void Close(){Walk.Paths.Close();BoundaryStudy.Close();ArbitrationTrace.Close();TelegraphLog.Close();if(motionLog!=null){motionLog.Dispose();motionLog=null;}if(experience!=null){experience.Dispose();experience=null;}if(trace!=null)trace.Dispose();if(tape!=null)tape.Dispose();trace=null;tape=null;}
        internal static void Record(State s,int key){
            if(String.IsNullOrEmpty(folder))return;
            if(trace==null){
                // Stream before the run ends so long episodes never need an uncompressed
                // copy of hundreds of megabytes. The reader rechecks the gzip footer.
                Stream raw=File.Open(Path.Combine(folder,"states.jsonl.gz"),FileMode.CreateNew,FileAccess.Write,FileShare.Read);
                trace=new StreamWriter(new GZipStream(raw,CompressionMode.Compress),new System.Text.UTF8Encoding(false),16384);
                tape=new BinaryWriter(File.Open(Path.Combine(folder,"actions.bin"),FileMode.Create,FileAccess.Write,FileShare.Read));
            }
            bool newEnding=s.clues!=pastClues || s.hiddenDoor!=pastDoor || s.hiddenSeen!=pastSeen ||
                            s.emperorCleared!=pastEmperor || s.hiddenClear!=pastHidden;
            pastClues=s.clues;pastDoor=s.hiddenDoor;pastSeen=s.hiddenSeen;pastEmperor=s.emperorCleared;pastHidden=s.hiddenClear;
            bool social=s.freedHere!=previousFreed||s.castleServices!=previousService;
            previousFreed=s.freedHere;previousService=s.castleServices;
            tape.Write(key);
            if(!evidenceOnly){Experience(s,key);ResearchMotion(s,key);TelegraphLog.Frame(s,folder);}
            string items=String.Join(",",s.items??new string[0])+"/"+s.skull+"/"+s.essence;
            if((key&(Use|OK))!=0)lastTradeKey=s.frame;
            bool paid=previousGold!=s.gold||previousDark!=s.darkQuartz||previousBones!=s.bones||previousQ!=s.quartz;
            if(newEnding||(key&Use)!=0&&(priorTrace&Use)==0||s.frame-lastTradeKey<120&&paid||s.policyAction!=null||social||(t-idle>600 && t-idle<2300 && t%4==0)||s.hits!=null || s.deaths!=null || s.frame%60==0||prevRoom!=s.room||prevMap!=s.map||prevHp!=s.hp||prevShield!=s.shield||prevKills!=s.kills||items!=prevInventory||s.segments!=null||End){
                s.why=Why;s.riskChecks=riskCount;s.riskInputs=learnedActions;
                // Sparse evidence is written before the controller reply. The reply
                // updates a separate object and cannot backfill these observations.
                s.pathsTested=nav.proposals;s.pathsChosen=nav.plans;s.pathsLanded=nav.touchdowns;
                trace.WriteLine(evidenceOnly?JsonUtility.ToJson(new EvidenceFrame(s)):JsonUtility.ToJson(s));
            }
            priorTrace=key;previousGold=s.gold;previousDark=s.darkQuartz;previousBones=s.bones;previousQ=s.quartz;
            prevRoom=s.room;prevMap=s.map;prevHp=s.hp;prevShield=s.shield;prevKills=s.kills;prevInventory=items;
        }
    }
}
