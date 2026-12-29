using System;
using System.IO;
using System.Globalization;
using Clock=System.Diagnostics.Stopwatch;

namespace SkulGym {
    internal sealed partial class Walk {
        // A separate single-factor study. The existing ranker remains in the raw
        // log. Only the actor passed to the existing decision stack can change.
        internal static class Nomination {
            static readonly PrioritySpan evaluator=new PrioritySpan();
            static StreamWriter rows;
            static int decision=-1,baseSlot=-1,target=-1;
            static bool bounded;
            static string mode;
            static string F(float x){return x.ToString("R",CultureInfo.InvariantCulture);}
            internal static bool Active {get{return rows!=null;}}
            internal static void Start(string folder){
                mode=Environment.GetEnvironmentVariable("GYM_NOMINATION");
                if(String.IsNullOrEmpty(mode))return;
                if((mode!="control"&&mode!="bounded"&&mode!="local")||Active||!JointStudy.Active||!ActionOutcome.Enabled||
                    !NativeSlot.Enabled||!UnityEngine.Application.isBatchMode||
                    UnityEngine.SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Null||
                    Environment.GetEnvironmentVariable("PILOT_EVIDENCE_ONLY")!="yes")
                    throw new InvalidOperationException("isolated target study required");
                decision=baseSlot=target=-1;bounded=mode=="bounded";
                if(mode=="local")StageSignals.Start(folder);
                ThreatTrace.Start(folder,mode);
                LocalPursuit.Start(folder,mode);
                using(var g=new StreamWriter(new FileStream(Path.Combine(folder,"nomination-mode.txt"),FileMode.CreateNew,FileAccess.Write)))
                    g.WriteLine(mode);
                rows=new StreamWriter(new FileStream(Path.Combine(folder,"nomination.tsv"),FileMode.CreateNew,FileAccess.Write,FileShare.Read,32768));
                rows.WriteLine("tick\troom\tversion\tmode\tbaseSlot\tbaseId\tproposedSlot\tproposedId\tactualSlot\tactualId\tvalid\tstable\tnominal\tspan\tscale\trisk\tincRisk\tblocked\tincBlocked\twindow\tfirst\tpath\tforecastMask\tincMask\twork\thz");
            }
            internal static void End(){
                if(!Active)return;
                LocalPursuit.Close();ThreatTrace.Close();StageSignals.Close();rows.Dispose();rows=null;decision=baseSlot=target=-1;
            }
            internal static bool Offered(int tick){return Active&&decision==tick&&target!=baseSlot;}
            internal static void Consider(int tick,int room,int version,JointHorizon a,MotionWorld world,
                                          JointHorizon.Context s,int original,JointHorizon.Result full){
                if(!Active)return;
                if(tick<=decision||original<0||original>=a.targetCount)throw new InvalidOperationException("nomination order");
                long start=Clock.GetTimestamp();
                var r=full.valid?evaluator.Evaluate(a,world,s,original,PrioritySpan.Policy.Limited):full;
                long duration=Clock.GetTimestamp()-start;
                var old=a.targets[original];int selected=r.valid?r.selected:original;
                var option=a.targets[selected];
                if(selected!=original&&(!r.unanimous||r.nominal!=selected||r.best.actor!=selected||
                   r.best.risk>r.stay.risk||r.best.clipped>r.stay.clipped||r.best.lethal||r.best.unpriced||
                   option.hidden||option.id==0||option.id==old.id))throw new InvalidOperationException("risk assertion");
                var winner=selected==original?r.stay:r.best;
                decision=tick;baseSlot=old.slot;target=option.slot;
                if(mode=="local")bounded=StageSignals.Draw(tick,selected!=original);
                var issued=bounded?option:old;
                rows.WriteLine(String.Join("\t",tick,room,version,mode,old.slot,old.id,option.slot,option.id,issued.slot,issued.id,
                    r.valid?1:0,r.unanimous?1:0,a.targets[r.nominal].id,F(r.valid?evaluator.range:0),F(r.valid?evaluator.weight:0),
                    F(winner.risk),F(r.stay.risk),winner.clipped,r.stay.clipped,winner.window,winner.first,winner.path,
                    r.valid?a.choices[winner.path].Keys(0):0,r.valid?a.choices[r.stay.path].Keys(0):0,duration,Clock.Frequency));
            }
            internal static int Resolve(int tick,int winner){
                if(!Offered(tick))return winner;
                if(winner!=baseSlot||target<0)throw new InvalidOperationException("stale actor");
                return bounded?target:winner;
            }
        }
    }
}
