using System;
using System.IO;
using System.Globalization;
using Watch=System.Diagnostics.Stopwatch;

namespace SkulGym {
    internal sealed partial class Walk {
        // No return path to the controller. Log the switch offer before later
        // layers arbitrate it, then measure only the final action stream.
        internal static class ActionStudy {
            static StreamWriter output;
            static readonly ActionFootprint model=new ActionFootprint();
            static int offered=-1,fought=-1,actor,keys;
            static bool hazard,close;
            static float distance;
            static ActionFootprint.Estimate proposed;
            static long quoted;
            internal static bool Active {get{return output!=null;}}
            internal static void Start(string dir){
                string mode=Environment.GetEnvironmentVariable("GYM_AIR_STUDY");
                if(String.IsNullOrEmpty(mode))return;
                if(mode!="observe"||output!=null)throw new InvalidOperationException("Read-only motion observation");
                model.Reset();offered=fought=-1;
                output=new StreamWriter(new FileStream(Path.Combine(dir,"switch-history.tsv"),
                    FileMode.CreateNew,FileAccess.Write,FileShare.Read),new System.Text.UTF8Encoding(false),16384);
                output.WriteLine("tick\troom\tversion\tground\tcurrent\tnext\tfacing\tactor\tfight\tvoluntary\tproposed\tdanger\tnear\tgap\tready\tshield\tforecast\texpected\tsupport\tage\tissued\trising\torigin\tresolved\tlearned\tmove\thalf\tcases\tpriorGround\toutside\tinside\thigh\tlastSample\tprediction\tquoteMicros\tworkMicros");
            }
            internal static void End(){
                if(output!=null)output.Dispose();
                output=null;model.Reset();offered=fought=-1;
            }
            internal static void Fight(State s,int who){
                if(!Active)return;
                fought=s.frame;actor=who;
            }
            internal static int Actor(int tick){return Active&&tick==fought?actor:0;}
            internal static bool Fought(int tick){return Active&&tick==fought;}
            static ActionFootprint.Body Snapshot(Walk w,State s){
                ActionFootprint.Body b=new ActionFootprint.Body();
                b.tick=s.frame;b.room=s.room;b.version=w.version;b.facing=s.facing;
                b.held=s.held;b.sampled=s.sampled;b.x=s.footX;b.half=s.halfWidth;
                b.current=s.skull;b.ground=s.grounded;
                b.ready=s.hasCollider&&!s.blocked&&!s.dialogue;
                return b;
            }
            static ActionFootprint.Estimate Assess(Walk w,ActionFootprint.Body b,string next,int key){
                var edge=w.active;
                if(!b.ground&&edge!=null&&edge.a!=null&&edge.b!=null&&edge.a.id!=edge.b.id&&
                   b.tick>=w.begin&&b.tick-w.begin<120){
                    int sign=(key&3)==1?-1:(key&3)==2?1:0;
                    return model.Predict(b,next,sign,edge.b.l,edge.b.r);
                }
                ActionFootprint.Estimate e=new ActionFootprint.Estimate();e.last=-1;return e;
            }
            internal static void Consider(Walk w,State s,int action,bool danger,bool near,float gap){
                if(!Active)return;
                long time=Watch.GetTimestamp();
                offered=s.frame;keys=action;hazard=danger;close=near;distance=gap;
                proposed=Assess(w,Snapshot(w,s),s.nextSkull,action);
                quoted=Watch.GetTimestamp()-time;
            }
            static string F(float value){return value.ToString("R",CultureInfo.InvariantCulture);}
            static string Text(string x){return (x??"").Replace('\t',' ').Replace('\n',' ').Replace('\r',' ');}
            internal static bool Observe(Walk w,State s,int key){
                if(!Active)return false;
                bool issued=model.Rising(key);
                var body=Snapshot(w,s);
                bool voluntary=offered==s.frame;
                long begin=Watch.GetTimestamp();
                var estimate=voluntary?proposed:issued?Assess(w,body,s.nextSkull,key):new ActionFootprint.Estimate();
                ActionFootprint.Result result=model.Finish(body,key);
                long work=Watch.GetTimestamp()-begin;
                if(!issued&&!voluntary&&result.status==0)return false;
                var edge=w.active;
                output.WriteLine(String.Join("\t",s.frame,s.room,w.version,s.grounded?1:0,Text(s.skull),Text(s.nextSkull),s.facing,
                    Actor(s.frame),Fought(s.frame)?1:0,voluntary?1:0,voluntary?keys:0,
                    voluntary?(hazard?1:0):-1,voluntary?(close?1:0):-1,voluntary?F(distance):"",s.dashReady?1:0,F(s.shield),
                    F(s.forecastDelay),F(s.expectedStrike),edge!=null&&edge.b!=null?edge.b.id:-1,edge!=null?s.frame-w.begin:-1,
                    key,issued?1:0,result.status!=0?result.tick:-1,result.status,Text(result.role),
                    F(result.sample.relative),F(result.sample.half),estimate.n,estimate.ground,estimate.miss,
                    estimate.overlap?1:0,estimate.warning?1:0,issued||voluntary?estimate.last:-1,F(estimate.dx),
                    F((voluntary?quoted:0)*1000000f/Watch.Frequency),F(work*1000000f/Watch.Frequency)));
                return issued||voluntary;
            }
        }
    }
}
