// Synthetic fixture. No Unity process, game assets or training data needed.
using System;
using System.IO;
using System.Globalization;
using SkulGym;

class TraceExample {
    static string Mark(bool value){return value ? "1" : "0";}
    static int Button(int t) {
        if (t==3102) return 16;                 // unobserved final outcome
        if (t%31==2||t%31==3) return 18;       // held input
        if (t%31==15) return 17;
        if (t%31==22) return 24;               // drop
        if (t%107==0) return 16|64;            // mixed input
        return (t%3==0)?1:2;
    }
    static int Main(string[] args){
        CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
        var coverage=new TakeoffCoverage();
        var feedback=new DepartureFeedback();
        int prior=0;
        using (var tape=new BinaryWriter(new FileStream(Path.Combine(args[0],"actions.bin"),FileMode.CreateNew)))
        using (var trace=new StreamWriter(new FileStream(Path.Combine(args[0],"steering.tsv"),FileMode.CreateNew))){
            trace.WriteLine("tick\troom\tsampled\theld\tmask\twidth\theight\thead\taction\tground\tceiling\ty\tinputLock\tactorReady\tshownHp\ttransformed\tmotorValid\tchance\tupdateCount\tdepartureCount\tdeparted\tstill\tunconfirmed");
            for(int t=0;t<=3102;t++){
                int key=Button(t);
                bool transform=t%97==4,active=t%101!=4,blocked=t%149==16;
                int held=t%137==3 ? 0 : prior;
                bool ceiling=t%181==16,ground=t%31!=16&&!(t%31==3&&t%2==0);
                int room=1+t/700,seen=t%83==3?0:262143;
                string actor=(t/209%2==0?"first":"second"),action=(t/41%2==0?"using":"");
                var motor=new MotorFrame{ground=ground,ceiling=ceiling,valid=active&&!transform&&!blocked&&seen==262143,
                    held=held,room=room,form=actor,tick=t,y=ground?0f:.2f};
                feedback.Observe(motor,action,prior);
                tape.Write(key);
                bool requested=t%700==1;
                if(coverage.Include(t,requested,key))
                    trace.WriteLine(String.Join("\t",t,room,seen,held,key,".2",".9",actor,action,Mark(ground),Mark(ceiling),
                        motor.y.ToString("R"),Mark(blocked),Mark(active),10,Mark(transform),Mark(motor.valid),
                        feedback.Chance.ToString("R"),feedback.Count,feedback.Successes,
                        Mark(feedback.Departed),Mark(feedback.Stayed),Mark(feedback.Unconfirmed)));
                prior=key;
            }
            Console.WriteLine("synthetic inputs 3103 updates "+feedback.Count+" departed "+feedback.Successes);
        }
        return 0;
    }
}
