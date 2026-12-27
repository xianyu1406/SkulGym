using System;
using SkulGym;

class LaunchCoverageCheck {
    static int assertions;
    static void Require(bool ok) {
        assertions++;
        if (!ok) throw new InvalidOperationException("capture condition failed");
    }
    public static int Main() {
        int j=MotionFeedback.Jump;
        var w=new TakeoffCoverage();
        Require(w.Include(0,false,0));
        Require(!w.Include(1,false,0));
        Require(w.Include(2,false,j|64));
        Require(w.Include(3,false,0));
        Require(!w.Include(4,false,0));
        Require(w.Include(5,true,0));
        Require(w.Include(125,false,0));
        Require(!w.Include(126,false,0));
        Require(w.Include(127,false,j));
        Require(w.Include(128,false,j));
        Require(w.Include(129,false,0));
        Require(!w.Include(130,false,0));
        Require(w.Include(239,false,j));
        Require(w.Include(240,false,j));
        Require(w.Include(241,false,0));
        // General condition independent of previous requests or actor labels.
        var random=new Random(3217);
        for (int run=0;run<80;run++) {
            w=new TakeoffCoverage();int cut=-1,prior=0;
            for(int t=0;t<1834;t++) {
                bool key=random.Next(6)==0,request=random.Next(490)==0;
                int mask=(random.Next(1<<18)&~j)|(key?j:0);
                if(request) cut=t+120;
                bool expected=t%120==0||t<=cut||((prior|mask)&j)!=0;
                Require(w.Include(t,request,mask)==expected);
                prior=mask;
            }
        }
        Console.WriteLine("takeoff coverage checks "+assertions);
        return 0;
    }
}
