using System;
using SkulGym;
using Deck=SkulGym.MotionWorld.Deck;
using Body=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;
using Agent=SkulGym.JointHorizon;
using Enemy=SkulGym.JointHorizon.Candidate;
using Hazard=SkulGym.JointHorizon.Exposure;

internal static class CheckJointHorizon {
    static int count;
    static void Need(bool v,string why){
        count++;if(!v)throw new InvalidOperationException("test "+count+" "+why);
    }
    static Agent.Context Ready(){
        return new Agent.Context{body=new Body{x=0,y=0,facing=1,airLeft=1,canDash=true,floor=0,ignore=-1,height=1,width=.25f},
             dynamics=D.Default,health=90,shield=0,canJump=true,attackDelay=0,dashSafety=13,reach=1.16f};
    }
    static Enemy Target(float x,float y,int id){
        return new Enemy{id=id,slot=id,deck=0,x=x,y=y,half=.5f,height=1,gapX=Math.Max(0,Math.Abs(x)-.5f),
             gapY=Math.Abs(y),prior=Math.Max(0,Math.Abs(x)-.5f)+2.35f*Math.Abs(y)};
    }
    static MotionWorld Flat(){
        return new MotionWorld(new[]{new Deck(-30,30,0)},null,null);
    }
    static void Base(){
        var model=new Agent();var s=Ready();var plane=Flat();
        Need(!model.Propose(s,plane,0).valid,"empty");
        model.Add(Target(8,0,4));model.Add(Target(1,0,2));
        var result=model.Propose(s,plane,0);
        Need(result.selected==1&&result.valid&&result.unanimous&&!result.best.lethal,"accessible contact");
        Need(result.best.first==1&&result.best.window==22,"early strike window");
        Need(result.best.score<result.stay.score&&result.best.risk==0,"less effort");
        Need(s.body.x==0&&s.body.canDash&&s.body.y==0,"unchanged input");
        var alt=new Agent();s.body.facing=-1;
        alt.Add(Target(-8,0,4));alt.Add(Target(-1,0,2));
        var mirror=alt.Propose(s,plane,0);
        Need(mirror.selected==1&&mirror.best.score==result.best.score,"left-right");
        model.Clear();model.Add(Target(-1,0,2));model.Add(Target(-8,0,4));
        Need(model.Propose(s,plane,1).selected==0,"permutation");
        model.Clear();model.Add(Target(1,0,22));model.Add(Target(1,0,33));
        Need(model.Propose(s,plane,1).selected==1,"ties keep current");
        model.Clear();model.Add(Target(1,0,1));model.Add(Target(-1,0,1));
        Need(!model.Propose(s,plane,0).valid,"duplicate opponent");
    }
    static void Constraints(){
        var model=new Agent();var s=Ready();var plane=Flat();
        model.Add(Target(2,0,1));
        foreach(var path in model.choices){
            int k=path.Keys(0);
            Need((k&3)!=3&&(k&12)!=12,"legal chord");
            if(path.press==24)Need(!path.Possible(s,plane),"solid floor");
            if(path.press==32 && path.after==0 && path.dir<0)Need(!path.Possible(s,plane),"turn first");
            s.canJump=false;s.body.canDash=false;
            Need((path.press==0)==path.Possible(s,plane),"respect resources");
            s=Ready();
        }
        s.body.floor=-1;s.body.airLeft=0;
        foreach(var path in model.choices)if((path.press&16)!=0)Need(!path.Possible(s,plane),"no air jumps");
        s=Ready();s.body.floor=1;
        Need(!model.Propose(s,plane,0).valid,"unknown support");
        s=Ready();s.health=0;
        Need(!model.Propose(s,plane,0).valid,"not acting");
        var moving=Target(1,0,2);moving.vx=Single.NaN;
        model.Add(moving);Need(!model.Propose(Ready(),plane,0).valid,"invalid dynamics");
        model.Clear();
        for(int i=0;i<Agent.MaxTargets+1;i++)model.Add(Target(i,0,i));
        Need(!model.Propose(Ready(),plane,0).valid&&model.overflow,"truncation");
        model.Clear();model.Add(Target(1,0,2));
        Need(model.Propose(Ready(),plane,0).valid,"new observation");
    }
    static void Safety(){
        var model=new Agent();var s=Ready();var plane=Flat();
        var h=new Hazard{x=0,y=.5f,w=.4f,h=.55f,amount=9,start=8,end=12};
        Need(!h.Contains(s.body,7)&&h.Contains(s.body,8)&&!h.Contains(s.body,13),"temporal footprint");
        var oblique=h;oblique.ux=.70710677f;oblique.uy=.70710677f;
        oblique.w=5;oblique.h=5;oblique.rx=4;oblique.ry=.1f;oblique.x=2;
        Need(!oblique.Contains(s.body,8),"oriented narrow stripes");
        model.Add(Target(.7f,0,2));model.Add(h);
        var result=model.Propose(s,plane,0);
        Console.WriteLine("SAFETY "+result.defense.risk+" "+result.defense.score+" "+result.best.risk+" "+result.best.score+" "+result.attack.risk);
        Need(result.defense.risk==0&&result.best.risk==0,"safe alternative");
        Need(result.attack.risk==9,"danger during static attack");
        Need(result.best.path!=result.attack.path&&result.attack.unpriced,"no risk for range alone");
        Need(Agent.Conversion(0,0)==0&&Agent.Conversion(4,1)<Agent.Conversion(4,2),"completed history");
        s.landed=1;
        Need(!model.Propose(s,plane,0).valid,"reject contradictory evidence");
        s.landed=1;s.trials=32;
        Need(model.Propose(s,plane,0).best.loss==0,"little conversion");
        s.landed=31;
        Need(model.Propose(s,plane,0).best.risk==9,"experienced high-health opportunity");
        s.health=10;
        Need(model.Propose(s,plane,0).best.risk==0,"same evidence scarce health");
        s=Ready();s.shield=9;
        Need(model.Propose(s,plane,0).best.loss==0&&model.Propose(s,plane,0).best.risk==9,"shield");
        Need(Agent.Depletion(99,0,5)<Agent.Depletion(19,0,5),"scarcity");
        s=Ready();s.canJump=false;s.body.canDash=false;
        model.Clear();model.Add(Target(.5f,0,3));h.w=40;h.h=40;h.amount=130;model.Add(h);
        result=model.Propose(s,plane,0);
        Need(result.best.lethal&&result.best.risk==130,"one charge per hazard");
        s.protectedSteps=12;
        Need(!model.Propose(s,plane,0).best.lethal,"protection during risk");
        var hidden=Target(.3f,0,5);hidden.hidden=true;model.Clear();model.Add(hidden);
        Need(model.Propose(s,plane,0).best.window==0,"unavailable target");
    }
    static void Temporal(){
        var x=new Agent();var s=Ready();var m=Flat();
        x.Add(Target(12,0,8));var r=x.Propose(s,m,0);
        Need(r.best.remaining>0&&r.best.finishX>0,"time beyond horizon");
        var barrier=new MotionWorld(new[]{new Deck(-10,12,0)},new[]{-1f,20f,.9f,3f},null);
        var blocked=x.Propose(s,barrier,0);
        Need(blocked.best.finishX<.71f&&blocked.best.score>r.best.score,"collision affects contact");
        s=Ready();s.attackDelay=12;x.Clear();x.Add(Target(.3f,0,3));r=x.Propose(s,m,0);
        Need(r.best.first>=13&&r.best.window<=10,"delay");
        for(int i=0;i<50;i++)Need(r.Equals(x.Propose(s,m,0)),"fixed state repeat");
    }
    static StrikeLedger.Receipt Feed(StrikeLedger m,int start,int actor,int mode){
        Need(m.Offer(start,2,"a",actor,0,64,true),"new trial");
        Need(!m.Offer(start,2,"a",actor,0,64,true),"nonoverlap");
        int n,h;m.Recall("a",out n,out h);
        StrikeLedger.Receipt row;
        for(int i=1;i<=Agent.Horizon;i++){
            if(i==2&&mode!=0){
                m.Impact(start+i-1,actor,0);m.Impact(start+i-1,actor+1,Double.NaN);
                m.Impact(start+i-1,mode==2?actor+1:actor,4.1);
                if(mode==3)m.Impact(start+i-1,actor+1,3.1);
            }
            if(i==3&&mode==2)m.Impact(start+2,actor,6);
            var state=m.Advance(start+i+(mode==7?1:0),mode==4?3:2,mode==5?"b":"a",mode==6?0:64,mode!=8,out row);
            if(state==StrikeLedger.State.Settled)return row;
            int a,b;m.Recall("a",out a,out b);
            if(a!=n||b!=h||state!=StrikeLedger.State.Open)throw new Exception("future leakage");
        }
        throw new Exception("unfinished");
    }
    static void Past(){
        var m=new StrikeLedger();m.Reset();
        Need(!m.Offer(1,2,"a",5,64,64,true)&&!m.Offer(1,2,"a",5,0,192,true),"mixed or held");
        Need(!m.Offer(1,2,"a",0,0,64,true)&&!m.Offer(1,2,"a",5,0,64,false),"identity");
        var hit=Feed(m,2,-42,1);
        Need(hit.valid&&hit.landed&&hit.confirmed&&hit.first==3&&hit.before==0&&hit.settled==24,"credit");
        var miss=Feed(m,30,5,0);
        Need(miss.valid&&!miss.landed&&miss.before==1&&miss.hits==1&&miss.first==-1,"no observed hit");
        var wrong=Feed(m,60,7,2);
        Need(wrong.valid&&!wrong.landed&&wrong.victim==8,"first victim");
        for(int i=3;i<9;i++)Need(!Feed(m,90+i*30,17,i).valid,"ambiguous or missing");
        int a,b;m.Recall("a",out a,out b);Need(a==3&&b==1,"censored");
        m.Recall("b",out a,out b);Need(a==0&&b==0,"form separation");
        for(int i=0;i<32;i++)Feed(m,400+i*22,11,1);
        m.Recall("a",out a,out b);Need(a==32&&b==32,"bounded recent memory");
        Need(m.Offer(2000,3,"a",102,1,65,true)&&!m.Finish(2001,"end").valid,"truncation");
        m.Reset();m.Recall("a",out a,out b);Need(a==0&&b==0&&m.Available,"cold start");
    }
    static int Main(){
        try{Base();Constraints();Safety();Temporal();Past();Console.WriteLine("passed "+count);return 0;}
        catch(Exception e){Console.Error.WriteLine(e.Message);return 1;}
    }
}