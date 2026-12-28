using System;
using System.IO;
using System.Globalization;
using Watch=System.Diagnostics.Stopwatch;

namespace SkulGym {
    // The benchmark admits an arm only within the existing headless diagnostic
    // route writer. A public / normal run never opts into a research treatment.
    internal static class LiftStudy {
        static StreamWriter output;
        internal static bool Active { get {return output!=null;} }
        internal static bool Apply { get;private set; }
        static string F(float v){return v.ToString("R",CultureInfo.InvariantCulture);}
        internal static void Start(string path){
            string mode=Environment.GetEnvironmentVariable("GYM_LIFT_PREVIEW");
            if(String.IsNullOrEmpty(mode))return;
            if((mode!="observe"&&mode!="apply")||output!=null)
                throw new InvalidOperationException("unexpected preview selection");
            Apply=mode=="apply";
            using(var f=new StreamWriter(new FileStream(Path.Combine(path,"lift-mode.txt"),FileMode.CreateNew)))
                f.Write(mode);
            output=new StreamWriter(new FileStream(Path.Combine(path,"lift-bids.tsv"),
                 FileMode.CreateNew,FileAccess.Write,FileShare.Read),new System.Text.UTF8Encoding(false),65536);
            output.WriteLine("tick\troom\tversion\tstart\tgoal\tgoalX\tactor\tsamples\tlocal\tinspected\texposed\tbase\tpad\ttarget\tx\tspeed\tshift\tleft\tcenter\tright\tleftCost\tcenterCost\trightCost\tpenalty\tbaseValue\tquotedValue\taccepted\tproposal\tchanged\tapplied\teffective\tmatch\tsteps\tshots\tmicros\tcompared\trawTarget\tdirectTicks\tprefixTicks\tleftTicks\tcenterTicks\trightTicks\tleftX\tcenterX\trightX\tleftSlack\tcenterSlack\trightSlack\tvotes");
        }
        internal static void Record(State s,int version,int start,int goal,float gx,ContactPlanner.LiftBid q,
                                    ContactPlanner.Plan live,bool applied,long elapsed,ContactPlanner.TimeGate gate){
            if(output==null)return;
            int actual=live.first.valid?live.first.edge.target:-1;
            int original=q.inspected?(q.original.first.valid?q.original.first.edge.target:-1):actual;
            int proposal=q.adjust?q.alternative.first.edge.target:original;
            bool match=!q.inspected||live.Equals(applied?q.alternative:q.original);
            string actor=(s.skull??"").Replace('\t',' ').Replace('\n',' ').Replace('\r',' ');
            output.WriteLine(String.Join("\t",s.frame,s.room,version,start,goal,F(gx),actor,q.samples,q.within,
                q.inspected?1:0,q.exposed?1:0,original,q.exposed?q.edge.promise.source:-1,
                q.exposed?q.edge.promise.target:-1,F(q.edge.contact.x),F(q.speed),F(q.shift),
                q.left,q.middle,q.right,F(q.leftCost),F(q.midCost),F(q.rightCost),F(q.addition),
                F(q.original.cost),F(q.alternative.cost),q.adjust?1:0,proposal,q.changed?1:0,applied?1:0,
                actual,match?1:0,q.steps,q.shots,F(elapsed*1000000f/Watch.Frequency),
                gate.contrasted?1:0,gate.rawTarget,gate.directTicks,q.edge.ticks,
                q.leftEnd.ticks,q.midEnd.ticks,q.rightEnd.ticks,F(q.leftEnd.x),F(q.midEnd.x),F(q.rightEnd.x),
                gate.left,gate.middle,gate.right,gate.votes));
        }
        internal static void Close(){
            var f=output;output=null;Apply=false;
            if(f!=null)f.Dispose();
        }
    }
}
