using System;
using SkulGym;
class DepartureCheck {
    static int n;
    static void Check(bool q){n++;if(!q)throw new Exception("check "+n);}
    public static int Main(){
        foreach(string opaque in new[]{"", "1", "unknown", "other"}){
            var m=new DepartureFeedback();
            var s=new MotorFrame{tick=0,valid=true,room=1,form="actor",ground=true};
            m.Observe(s,opaque,0);Check(!m.ShouldHold());
            int next=16;int delayed=0;int count=0;int seen=0;
            for(int i=1;i<200;i++){
                s.tick=i;s.held=next;
                if(next==16){count++;Check(!m.Waiting);}
                m.Observe(s,opaque,next);
                if(m.ShouldHold()){Check(++delayed<12);next=0;}
                else{delayed=0;next=16;}
                if(m.Stayed)seen++;
            }
            Check(count==seen&&m.Count==seen&&m.Successes==0&&count>16&&count<36);
            Check(m.Chance<.15f);
            s.tick++;s.held=0;m.Observe(s,opaque+"x",0);
            Check(!m.ShouldHold()&&m.Chance>.5f);
            s.tick++;s.held=17;s.ground=false;m.Observe(s,opaque+"x",17);
            Check(m.Departed&&m.Successes==1&&!m.ShouldHold());
            s.tick++;s.held=0;s.ground=true;m.Observe(s,opaque,0);
            s.tick++;s.held=0;m.Observe(s,opaque,16);
            Check(m.Unconfirmed&&m.Count==count+1);
            s.tick++;s.held=16;s.ceiling=true;m.Observe(s,opaque,16);
            Check(m.Unconfirmed&&!m.Stayed);
            s.ceiling=false;s.tick++;s.held=0;s.room=2;m.Observe(s,opaque,0);
            Check(m.Consecutive==0&&!m.ShouldHold());
            s.tick++;s.held=16;s.form="new";m.Observe(s,opaque,16);
            Check(m.Count==count+1);
            s.tick+=2;s.held=0;m.Observe(s,opaque,0);Check(!m.ShouldHold());
            s.tick=0;m.Observe(s,opaque,0);
            Check(m.Count==0&&m.Chance>.5f);
        }
        Console.WriteLine("Departure checks passed "+n);
        return 0;
    }
}
