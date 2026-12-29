using System;
using SkulGym;
internal static class CheckDecisionCoin {
    static int checks;
    static void Require(bool value){if(!value)throw new Exception("assignment "+checks);checks++;}
    static void Reject(Action act){
        try{act();}catch(ArgumentException){checks++;return;}catch(InvalidOperationException){checks++;return;}
        throw new Exception("expected rejection");
    }
    static int Main(){
        var x=new DecisionCoin();var y=new DecisionCoin();
        Reject(()=>x.Observe(0,true));
        Reject(()=>x.Initialize(null,400));Reject(()=>x.Initialize(new byte[]{0},24000));
        byte[] p=new byte[32];
        for(int k=0;k<p.Length;k++)p[k]=(byte)(k*137+5);
        x.Initialize(p,24000);y.Initialize(p,24000);
        p[0]=0;
        Require(!x.Observe(1,false).eligible&&x.Consumed==0);
        Require(x.Observe(5,true).arm==1);
        Require(!x.Observe(124,true).eligible&&x.Consumed==1);
        Require(x.Observe(125,true).arm==0);
        Require(x.Observe(245,true).arm==1);
        Reject(()=>x.Observe(245,true));Reject(()=>x.Observe(201,true));
        Require(x.EligibleAt==365);
        Require(!x.Observe(23880,true).eligible&&!x.Observe(23999,true).eligible);
        Reject(()=>x.Observe(24000,true));
        x.Initialize(p,24000);y.Initialize(p,24000);
        int before=-120,uses=0;
        for(int j=0;j<24000;j+=6){
            bool eventNow=j%18!=0;
            var a=x.Observe(j,eventNow);
            if(a.eligible){
                var b=y.Observe(j,true);
                Require(b.arm==a.arm&&b.index==a.index&&b.eligible);
                Require(a.index==uses&&a.arm==((p[uses/8]>>(uses%8))&1));
                Require(j>=before+120&&a.nextTick==j+120);
                before=j;uses++;
            }else Require(a.arm==-1&&a.index==-1);
        }
        Require(x.Consumed==uses&&y.Consumed==uses&&uses<=200&&uses>100);
        Console.WriteLine("PASS "+checks+" checks including spacing, suffix, timing and non-consumption");
        return 0;
    }
}
