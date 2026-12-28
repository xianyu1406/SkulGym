using System;
using System.IO;
using System.Globalization;

namespace SkulGym {
    // Observation and execution share the same per-run learner. Only the
    // hypothetical body in the navigation solver receives the measured path.
    internal sealed partial class Walk {
        readonly DashResponse dashFeedback=new DashResponse();
        DashResponse.Path curve;
        int observationVersion,observedTick=-1,curveRequests;
        bool recordedValid;
        internal static class DashStudy {
            static StreamWriter samples,decisions;
            internal static bool Active {get{return samples!=null;}}
            internal static bool Apply {get;private set;}
            internal static void Begin(string path){
                string mode=Environment.GetEnvironmentVariable("GYM_DASH_RESPONSE");
                if(String.IsNullOrEmpty(mode))return;
                if(Active||(mode!="observe"&&mode!="apply")||LiftStudy.Apply||!LiftStudy.Active)
                    throw new InvalidOperationException("isolated dash experiment required");
                Apply=mode=="apply";
                using(var f=new StreamWriter(new FileStream(Path.Combine(path,"dash-mode.txt"),FileMode.CreateNew)))f.Write(mode);
                samples=Open(path,"dash-samples.tsv");
                decisions=Open(path,"dash-use.tsv");
                samples.WriteLine("tick\tstart\tactor\thold\tduration\tcurve");
                decisions.WriteLine("tick\troom\tactor\trequests\tused\tlearned\tcontrol\toldDuration\toldReach\tduration\thold\tfrom\tcurve");
            }
            static StreamWriter Open(string path,string name){
                return new StreamWriter(new FileStream(Path.Combine(path,name),FileMode.CreateNew,FileAccess.Write,FileShare.Read),
                                        new System.Text.UTF8Encoding(false),65536);
            }
            internal static void Close(){
                if(samples!=null)samples.Dispose();
                if(decisions!=null)decisions.Dispose();
                samples=null;decisions=null;Apply=false;
            }
            static string Name(string s){return (s??"").Replace('\t',' ').Replace('\r',' ').Replace('\n',' ');}
            static string F(float f){return f.ToString("R",CultureInfo.InvariantCulture);}
            static string Values(float[] a){return String.Join(",",Array.ConvertAll(a,x=>F(x)));}
            internal static void Learned(string role,DashResponse.Sample sample){
                samples.WriteLine(String.Join("\t",sample.through,sample.start,Name(role),sample.hold,sample.position.Length,
                                              Values(sample.position)));
            }
            internal static bool Finish(Walk w,State s,int keys){
                if(!Active)return false;
                bool command=(keys&32)!=0;
                if(w.curveRequests>0||command){
                    var d=w.motor.Estimate();
                    var x=w.curve;
                    decisions.WriteLine(String.Join("\t",s.frame,s.room,Name(s.skull),w.curveRequests,
                        x!=null&&Apply&&w.curveRequests>0?1:0,w.dashFeedback.Accepted,keys,d.duration,F(d.reach),
                        x==null?0:x.offset.Length,x==null?0:x.hold,x==null?"":String.Join(",",x.times),
                        x==null?"":Values(x.offset)));
                }
                return command||w.curveRequests>0;
            }
        }
        void LearnDash(State s,MotorFrame motorFrame,int previous){
            observedTick=s.frame;observationVersion=version;recordedValid=motorFrame.valid;curveRequests=0;
            if(!DashStudy.Active)return;
            if(s.frame==0)dashFeedback.Reset();
            var r=new DashResponse.Observation{frame=motorFrame,action=s.actionType=="Dash",geometry=version,hurt=s.taken};
            var sample=dashFeedback.Observe(r,previous);
            if(sample!=null)DashStudy.Learned(s.skull,sample);
            curve=dashFeedback.Forecast(s.skull,s.frame);
        }
        MotionFeedback.Dynamics Dynamics(State s){
            var d=motor.Estimate();
            if(!DashStudy.Active||observedTick!=s.frame)return d;
            curveRequests++;
            if(DashStudy.Apply&&curve!=null)d.Calibrate(curve.offset,curve.hold);
            return d;
        }
        void ResumeDash(ref MotionWorld.Body actor,MotionFeedback.Dynamics d){
            if(d.measuredX==null||dashFeedback.Duration<=0||dashFeedback.Duration>=d.duration)return;
            actor.dashLeft=d.duration-dashFeedback.Duration;
            actor.dashSide=dashFeedback.Direction;actor.canDash=false;
        }
    }
}
