using System;
using System.IO;
using SkulGym;
using G=SkulGym.PursuitGate;

internal static class CheckPursuitGate {
    static int n;
    static void Need(bool value){if(!value)throw new InvalidDataException("condition "+n);n++;}
    static ActivationHistory.Odds yes=new ActivationHistory.Odds(.99,24);
    static ActivationHistory.Odds no=new ActivationHistory.Odds(.10,22);
    static G.Frame Frame(int t){
        return new G.Frame{tick=t,room=1,version=4,epoch=1,form="demo",actor=-20,command=t==0?18:2,held=t==1?18:2,
            ground=true,surface=1,ready=true,visible=true,active=true,events=11};
    }
    static G Waiting(){
        var g=new G();
        Need(g.Advance(Frame(0),no).newEdge);
        Need(g.Advance(Frame(1),yes).state==G.Status.Waiting);
        return g;
    }
    internal static void Main(){
        var a=Waiting();
        Need(a.Advance(Frame(2),no).state==G.Status.Confidence);
        var response=a.Advance(Frame(3),yes);
        Need(response.state==G.Status.Offer&&response.origin==0&&response.age==3&&response.kind==ArrivalWindow.Ground);
        Need(a.Advance(Frame(4),yes).state==G.Status.Idle);
        var p=Frame(2);p.actor=-12;a=Waiting();
        Need(a.Advance(p,yes).state==G.Status.Changed&&a.Advance(Frame(3),yes).state==G.Status.Idle);
        p=Frame(2);p.surface=4;Need(Waiting().Advance(p,yes).state==G.Status.Changed);
        p=Frame(2);p.events=12;Need(Waiting().Advance(p,yes).state==G.Status.Actuated);
        p=Frame(2);p.command=64;Need(Waiting().Advance(p,yes).state==G.Status.Waiting);
        p=Frame(2);p.command=16;a=Waiting();response=a.Advance(p,yes);
        Need(response.state==G.Status.Superseded&&response.newEdge);
        p=Frame(2);p.held=1;Need(Waiting().Advance(p,yes).state==G.Status.NoEcho);
        Need(Waiting().Advance(Frame(3),yes).state==G.Status.Gap);
        a=Waiting();for(int j=2;j<=G.Lifetime;j++)Need(a.Advance(Frame(j),no).state==G.Status.Confidence);
        Need(a.Advance(Frame(25),yes).state==G.Status.Expired);
        p=Frame(2);Need(Waiting().Advance(p,new ActivationHistory.Odds(1,0)).state==G.Status.Confidence);
        p=Frame(2);p.controllerChanged=true;Need(Waiting().Advance(p,yes).state==G.Status.Changed);
        p=Frame(2);p.version=5;Need(Waiting().Advance(p,yes).state==G.Status.Changed);
        a=Waiting();a.Reset();Need(a.Advance(Frame(2),yes).state==G.Status.Idle);
        Console.WriteLine("PASS "+n+" causal acknowledgement and target validity checks");
    }
}
