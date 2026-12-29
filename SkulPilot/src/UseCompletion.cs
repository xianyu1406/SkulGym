using System;
using System.IO;
using System.Globalization;

namespace SkulGym {
    // Timestamps are supplied by the underlying interaction in its own clock.
    // Only the next generic request can observe a later, confirmed time origin.
    internal sealed class CompletionMemory {
        internal struct Decision {
            internal int origin,objectId;
            internal float later;
        }
        int issued=-1,sentRoom,button,target,answered=-1,phase;
        float stamp;
        internal int Room{get;private set;}
        internal void Begin(int tick,int room,int held,int sampled){
            Room=room;
            if(room!=sentRoom)answered=-1;
            if(issued>=0){
                if(phase==2&&issued+1==tick&&sampled==262143&&held==button&&room==sentRoom)answered=issued;
                issued=-1;phase=0;
            }
        }
        internal void Sent(int tick,int room,int key,int id){
            answered=-1;issued=-1;phase=0;
            if(room!=Room||id==0||(key&2048)==0)return;
            issued=tick;sentRoom=room;button=key;target=id;
        }
        internal void Returned(int tick,int id){
            if(issued>=0&&tick==issued&&id==target&&phase==0)phase=1;
        }
        internal void ReadClock(int tick,float now){
            if(issued>=0&&tick==issued&&phase==1&&now>=0&&!Single.IsInfinity(now)){
                stamp=now;phase=2;
            }
        }
        internal Decision At(int tick,int lastUse,float original,float now){
            var r=new Decision{origin=-1,later=original};
            if(answered<0||answered!=lastUse||answered>=tick||stamp<=original||stamp>now)return r;
            r.origin=answered;r.later=stamp;r.objectId=target;return r;
        }
    }

    // Both limits are additional to the existing issue-to-issue check in DoUse.
    // Return one of the two actual timestamps. Never synthesize a shifted clock.
    internal static class ReceiptDelay {
        internal static float Reference(bool full,bool shorter,float original,float observed,float now){
            if(full&&shorter)throw new ArgumentException("exclusive delay modes");
            if(observed<original||observed>now||Single.IsNaN(observed)||Single.IsNaN(now)||
                Single.IsNaN(original)||Single.IsInfinity(now)||Single.IsInfinity(original))
                throw new ArgumentOutOfRangeException("observed");
            // When the shorter extra interval has elapsed, the normal 209 ms check still applies.
            return full||(shorter&&now-observed<.200f)?observed:original;
        }
    }

    internal static class UseCompletion {
        static CompletionMemory memory;
        static StreamWriter log;
        static int request=-1;
        static bool active,shorter;
        static string F(float v){return v.ToString("R",CultureInfo.InvariantCulture);}
        internal static void Start(string dir){
            string mode=Environment.GetEnvironmentVariable("GYM_USE_CLOCK");
            if(String.IsNullOrEmpty(mode))return;
            if((mode!="observe"&&mode!="apply"&&mode!="receipt")||memory!=null)
                throw new InvalidOperationException("Unsupported interaction timing");
            memory=new CompletionMemory();active=mode=="apply";shorter=mode=="receipt";request=-1;
            using(var f=new StreamWriter(new FileStream(Path.Combine(dir,"use-mode.txt"),FileMode.CreateNew)))f.Write(mode);
            log=new StreamWriter(new FileStream(Path.Combine(dir,"use-feedback.tsv"),FileMode.CreateNew,FileAccess.Write,FileShare.Read),
                new System.Text.UTF8Encoding(false),32768);
            log.WriteLine("tick\troom\tlast\tprevious\tnow\toriginal\tack\tobject\tlater\teffective\tbefore\tafter\tshorter\tselected");
        }
        internal static void End(){
            if(log!=null)log.Dispose();
            log=null;memory=null;request=-1;active=false;shorter=false;
        }
        internal static void Begin(int t,int room,int held,int sampled){
            if(memory!=null)memory.Begin(t,room,held,sampled);
        }
        internal static void Issued(int t,int room,int key,int id){
            if(memory!=null&&request==t)memory.Sent(t,room,key,id);
        }
        internal static void Returned(int t,int id){
            if(memory!=null)memory.Returned(t,id);
        }
        internal static void Sampled(int t,float now){
            if(memory!=null)memory.ReadClock(t,now);
        }
        internal static float Origin(int t,int lastUse,int previous,float original,float now){
            if(memory==null)return original;
            var q=memory.At(t,lastUse,original,now);
            float chosen=ReceiptDelay.Reference(active,shorter,original,q.later,now);
            bool legal=t-lastUse>=15&&(previous&2048)==0;
            bool before=legal&&now-original>=.209f;
            bool after=legal&&now-q.later>=.209f;
            bool extra=before&&now-q.later>=.200f;
            bool selected=legal&&now-chosen>=.209f;
            if(selected!=(active?after:shorter?extra:before)||after&&!extra||extra&&!before)
                throw new InvalidOperationException("Inconsistent request clocks");
            if(selected)request=t;
            log.WriteLine(String.Join("\t",t,memory.Room,lastUse,previous,F(now),F(original),q.origin,q.objectId,
                                      F(q.later),F(chosen),before?1:0,after?1:0,extra?1:0,selected?1:0));
            return chosen;
        }
    }
}
