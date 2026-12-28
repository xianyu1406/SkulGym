using System;
using SkulGym;

internal class CheckUseCompletion {
    static int n;
    static void Need(bool ok,string name){if(!ok)throw new Exception(name);n++;}
    static CompletionMemory Probe(int fault){
        var m=new CompletionMemory();
        m.Begin(27,2,0,262143);
        if(fault==1)return m;
        m.Sent(27,fault==2?1:2,fault==3?2:2048,fault==4?0:-37);
        if(fault==5)m.ReadClock(27,4.18f);
        m.Returned(fault==6?28:27,fault==7?-9:-37);
        if(fault!=8&&fault!=5)m.ReadClock(fault==9?28:27,fault==10?Single.NaN:4.18f);
        if(fault==11)return m;
        m.Begin(fault==12?29:28,fault==13?4:2,fault==14?0:2048,fault==15?7:262143);
        if(fault==16)m.Begin(29,9,0,262143);
        if(fault==17)m.Sent(30,2,2048,-39);
        return m;
    }
    public static int Main(){
        for(int i=1;i<=17;i++){
            var d=Probe(i).At(55,27,4f,4.21f);
            Need(d.origin==-1&&d.later==4,"false credit "+i);
        }
        var memory=Probe(0);
        var r=memory.At(55,27,4f,4.21f);
        Need(r.origin==27&&r.objectId==-37&&r.later==4.18f,"confirmed");
        Need(memory.At(55,27,4f,4.1f).origin<0,"backward");
        Need(memory.At(27,27,4f,4.2f).origin<0,"same tick");
        Need(memory.At(55,28,4f,4.2f).origin<0,"prior use");
        Need(memory.At(55,27,4.2f,4.4f).origin<0,"no advance");
        for(int j=0;j<600;j++){
            float now=4f+j/1000f;
            var decision=memory.At(55,27,4f,now);
            Need(decision.later>=4f&&decision.later<=now,"boundary");
            Need(now-decision.later<.209f||now-4>=.209f,"earlier request");
        }
        Console.WriteLine("Interaction checks "+n);return 0;
    }
}