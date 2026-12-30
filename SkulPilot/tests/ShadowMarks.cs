using System;
using SkulGym;
using Monitor=SkulGym.ObservedFlight;
using Mark=SkulGym.ObservedFlight.Boundary;
using Code=SkulGym.ObservedFlight.Signal;

internal static class ShadowMarks {
    static int checks;
    static void Check(bool ok){
        if(!ok)throw new Exception("check "+(checks+1));
        checks++;
    }
    static Mark Example(int time){
        return new Mark{tick=time,room=3,version=2,actor=9,issued=2,held=2,stage=4,
            source=1,target=2,goal=3,eligible=true,present=true,fought=true,form="a"};
    }
    static void Refuse(Mark next){
        var probe=new Monitor.Scope();
        Check(probe.Advance(Example(0))==Code.Open&&probe.age==1&&!probe.verified);
        Check(probe.Advance(next)==Code.Break&&probe.age==0&&!probe.verified);
        Check(probe.Advance(Example(2))==Code.Open&&!probe.verified&&probe.samples==2);
    }
    static void Run(){
        var v=Example(1);v.actor=7;Refuse(v);
        v=Example(1);v.held=0;Refuse(v);
        v=Example(1);v.form="second";Refuse(v);
        v=Example(1);v.version=4;Refuse(v);
        v=Example(1);v.room=5;Refuse(v);
        v=Example(1);v.source=2;Refuse(v);
        v=Example(1);v.target=4;Refuse(v);
        v=Example(1);v.goal=5;Refuse(v);
        var q=new Monitor.Scope();v=Example(0);v.stage=0;
        Check(q.Advance(v)==Code.Eligible);
        v=Example(1);v.present=false;
        Check(q.Advance(v)==Code.Absent&&q.windows==0);
        v=Example(2);v.eligible=false;v.issued=66;
        Check(q.Advance(v)==Code.NotReady&&q.windows==0);
        v=Example(3);v.eligible=false;v.stage=0;
        Check(q.Advance(v)==Code.Outside&&q.windows==0);
        v=Example(4);v.stage=3;
        Check(q.Advance(v)==Code.Open&&q.windows==1);
        v=Example(5);v.stage=0;
        Check(q.Advance(v)==Code.Continue&&q.verified);
        v=Example(6);v.fought=false;
        Check(q.Advance(v)==Code.Continue&&!q.verified);
        v=Example(7);
        Check(q.Advance(v)==Code.Continue&&!q.verified);
        var p=new Monitor.Scope();
        for(int t=0;t<300;t++){
            var c=p.Advance(Example(t));
            if(t/25*24+t%25>=256)Check(c==Code.Budget);
            else if(t%25==24)Check(c==Code.Break);
            else if(t%25==0)Check(c==Code.Open&&!p.verified);
            else Check(c==Code.Continue&&p.verified&&p.age==t%25+1);
        }
        Check(p.samples==256&&p.windows==11);
        var m=new Monitor.Scope();
        for(int i=0;i<140;i++){
            v=Example(i);v.eligible=i%2==0;
            var code=m.Advance(v);
            Check(code==(i%2==1?Code.NotReady:i<128?Code.Open:Code.Budget));
        }
        Check(m.windows==64&&m.samples==64);
        var z=new Monitor.Scope();v=Example(0);v.actor=0;
        Check(z.Advance(v)==Code.Open&&!z.verified);
        v.tick=1;Check(z.Advance(v)==Code.Continue&&!z.verified);
        bool refused=false;
        try{z.Advance(v);}catch(System.IO.InvalidDataException){refused=true;}
        Check(refused);
    }
    public static int Main(){
        try{Run();Console.WriteLine("PASS "+checks+" checks");return 0;}
        catch(Exception e){Console.Error.WriteLine(e.Message);return 1;}
    }
}
