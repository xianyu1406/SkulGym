using System;
using System.IO;
namespace SkulGym {
    // The stage log never suggests or submits controls. It stores the result of
    // exactly one pass through the existing stack, including emergency actions.
    internal static class StageSignals {
        static StreamWriter trace,draw;
        const int Missing=Int32.MinValue;
        static int tick,fromNav,fromFight,navCount,fights;
        static readonly int[] stages=new int[11];
        static readonly DecisionCoin assignment=new DecisionCoin();
        static StreamWriter Writer(string folder,string name){
            return new StreamWriter(new FileStream(Path.Combine(folder,name),FileMode.CreateNew,FileAccess.Write,FileShare.Read,65536));
        }
        internal static void Start(string folder){
            if(trace!=null)throw new InvalidOperationException("existing trace");
            string data=Environment.GetEnvironmentVariable("GYM_ASSIGNMENT");
            byte[] plan=Convert.FromBase64String(data);
            if(plan.Length!=32||data!=Convert.ToBase64String(plan))throw new InvalidOperationException("allocation");
            assignment.Initialize(plan,24000);
            StartObservation(folder);
            draw=Writer(folder,"assignment.tsv");
            draw.WriteLine("tick\tdifferent\teligible\tindex\tarm\tnext");
        }
        internal static void StartObservation(string folder){
            if(trace!=null)throw new InvalidOperationException("duplicate stage recorder");
            tick=-1;
            trace=Writer(folder,"key-stages.tsv");
            trace.WriteLine("tick\troom\tnavCount\tnav\tfights\tfight\tcore\tclearance\trecovery\tprotect\tretime\tresolve\tinstant\tpassage\tfinish\tspend\tcontact\tissued");
        }
        internal static void Begin(int time){
            if(trace==null)return;
            if(time!=tick+1)throw new InvalidOperationException("chronology");
            tick=time;navCount=fights=0;fromNav=fromFight=Missing;
            for(int j=0;j<stages.Length;j++)stages[j]=Missing;
        }
        internal static bool Draw(int time,bool changed){
            if(trace==null||tick!=time)throw new InvalidOperationException("out of sequence");
            var x=assignment.Observe(time,changed);
            draw.WriteLine(String.Join("\t",time,changed?1:0,x.eligible?1:0,x.index,x.arm,x.nextTick));
            return x.eligible&&x.arm==1;
        }
        internal static int Nav(int key){if(trace!=null){fromNav=key;navCount++;}return key;}
        internal static int Fight(int key){if(trace!=null){fromFight=key;fights++;}return key;}
        internal static int At(int slot,int key){
            if(trace!=null){
                if(stages[slot]!=Missing)throw new InvalidOperationException("duplicate stage");
                stages[slot]=key;
            }
            return key;
        }
        // Does the candidate preserve the result of each activated stage?
        internal static bool Unchanged(int key){
            if(trace==null||stages[0]==Missing||stages[9]==Missing)return false;
            for(int i=0;i<10;i++)if(stages[i]!=Missing&&stages[i]!=key)return false;
            return true;
        }
        internal static void Finish(int time,int room,int issued){
            if(trace==null)return;
            if(time!=tick||stages[0]==Missing||stages[7]==Missing||stages[9]==Missing)
                throw new InvalidOperationException("missing decision");
            trace.WriteLine(String.Join("\t",tick,room,navCount,fromNav,fights,fromFight,stages[0],stages[1],stages[2],
                stages[3],stages[4],stages[5],stages[6],stages[7],stages[8],stages[9],stages[10],issued));
        }
        internal static void Close(){
            if(trace==null)return;
            trace.Dispose();if(draw!=null)draw.Dispose();trace=draw=null;
        }
    }
}
