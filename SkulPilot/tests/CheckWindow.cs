using System;
using System.IO;
using System.Text;
using SkulGym;
using J=SkulGym.JointHorizon;
using W=SkulGym.ArrivalWindow;

internal class CheckWindow {
    static int n;
    static void Need(bool ok){if(!ok)throw new InvalidDataException("window case "+n);n++;}
    static ActivationHistory Book(int hits,int size){
        var data=new MemoryStream();
        var bin=new BinaryWriter(data);
        bin.Write(Encoding.ASCII.GetBytes("SGRATES1"));
        bin.Write(1);bin.Write((byte)0);bin.Write(0);bin.Write(hits);bin.Write(size);
        bin.Write(hits);bin.Write(size);bin.Flush();data.Position=0;
        return ActivationHistory.Load(data);
    }
    static void Main(){
        var stats=Book(10,10);
        Need(stats.Examples==10);
        Need(stats.Score(false,null).chance>.98);
        Need(stats.Score(false,"new").count==0&&stats.Score(false,"new").chance<stats.Score(false,"").chance);
        bool stopped=false;
        try{Book(6,3);}catch(InvalidDataException){stopped=true;}
        Need(stopped);
        var a=new W();var hazard=new J();
        var baseDeck=new MotionWorld.Deck(-20,20,0);
        var flat=new MotionWorld(new[]{baseDeck},null,null);
        var v=new W.Input{valid=true,kind=W.Ground,hazardsKnown=true,probability=.98,counts=90,registered=true,
            body=new MotionWorld.Body{x=0,y=0,width=.25f,height=1f,floor=0,airLeft=1,facing=1,ignore=-1},
            command=2,reach=1.16f,physics=MotionFeedback.Dynamics.Default,
            target=new J.Candidate{id=7,x=1.5f,y=3,half=.35f,height=1.4f}};
        var response=a.Compare(v,flat,hazard);
        Need(response.suggested&&response.key==18&&response.minAdvance>0&&response.minContacts>0&&response.support==0);
        Need(response.tested==30&&response.steps<=30*88);
        Need(response.landingMax>J.Horizon);
        var old=a.forecasts[W.Branches].landing;
        var next=a.Compare(v,flat,hazard);
        Need(next.suggested&&a.forecasts[W.Branches].landing==old&&next.steps==response.steps);
        var g=v;g.target.y=0;Need(a.Compare(g,flat,hazard).reason==W.Denial.NoEarlier);
        g=v;g.previous=16;Need(a.Compare(g,flat,hazard).reason==W.Denial.Busy);
        g=v;g.command=64;Need(a.Compare(g,flat,hazard).key==64&&!a.Compare(g,flat,hazard).suggested);
        g=v;g.body.ceiling=true;Need(a.Compare(g,flat,hazard).reason==W.Denial.Roof);
        g=v;g.kind=W.Down;Need(a.Compare(g,flat,hazard).reason==W.Denial.Resources);
        g=v;g.kind=W.Air;g.body.floor=-1;g.body.airLeft=0;Need(a.Compare(g,flat,hazard).reason==W.Denial.Resources);
        g=v;g.hazardsKnown=false;Need(a.Compare(g,flat,hazard).reason==W.Denial.Missing);
        g=v;g.target.hidden=true;Need(a.Compare(g,flat,hazard).reason==W.Denial.Target);
        g=v;g.counts=0;Need(a.Compare(g,flat,hazard).reason==W.Denial.Estimate);
        g=v;g.probability=Double.NaN;Need(a.Compare(g,flat,hazard).reason==W.Denial.Estimate);
        var low=new MotionWorld(new[]{baseDeck},new float[]{-10,10,1.4f,-1},null);
        Need(a.Compare(v,low,hazard).reason==W.Denial.HardContact);
        var spikes=new MotionWorld(new[]{baseDeck},null,new float[]{0,2,12,3});
        Need(a.Compare(v,spikes,hazard).reason==W.Denial.StaticDanger);
        for(int j=0;j<70;j++)hazard.Add(new J.Exposure{x=32,y=10,w=.25f,h=.25f,start=1,end=22,amount=10});
        hazard.Add(new J.Exposure{x=.9f,y=2.3f,w=.7f,h=.32f,start=1,end=22,amount=10});
        Need(a.Compare(v,flat,hazard).reason==W.Denial.NewThreat);
        Need(a.forecasts[W.Branches].high!=0);
        hazard.Clear();
        var two=new MotionWorld(new[]{new MotionWorld.Deck(-20,20,0,true),new MotionWorld.Deck(-20,20,-3)},null,null);
        g=v;g.kind=W.Down;g.target.y=-3;g.target.height=.6f;
        var result=a.Compare(g,two,hazard);
        Need(result.suggested&&result.support==1&&result.key==26);
        Console.WriteLine("PASS "+n+" onset, pursuit, delay, landing, protection and boundary tests");
    }
}
