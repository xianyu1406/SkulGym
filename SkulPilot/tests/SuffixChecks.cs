using System;
using SkulGym;
using R=SkulGym.SuffixReview;
using P=SkulGym.AirCourse;
using M=SkulGym.MotionWorld;
using C=SkulGym.ContactPlanner;
using D=SkulGym.MotionFeedback.Dynamics;

internal static class SuffixChecks {
    static int n;
    static void Need(bool flag,string why){
        if(!flag)throw new Exception(why);
        n++;
    }
    static P.Observation State(){
        var d=D.Default;d.observedDash=3;
        return new P.Observation{
            world=new M(new[]{new M.Deck(-20,20,0)},null,null),known=true,
            body=new M.Body{x=1f,y=2f,width=.36f,height=1f,vy=.18f,airLeft=1,canDash=true,floor=-1,ignore=-1,facing=1},
            original=0,goal=0,goalX=0f,originalX=0f,held=2,jump=true,dash=true,model=d,
            warnings=new JointHorizon(),links=new C.Link[][]{new C.Link[0]}
        };
    }
    static P.Observation Next(P.Observation start,P.Flight f){
        var q=start;
        q.held=f.first;
        q.world.Step(ref q.body,q.model,q.held);
        q.incoming=q.held;
        q.warnings=new JointHorizon();
        return q;
    }
    static void Check(){
        var origin=State();var raw=P.Evaluate(origin,P.Full);var f=raw.selected;
        Need(f!=null&&f.time>1&&f.first<=2,"initial solution");
        var q=Next(origin,f);var p=P.Evaluate(q,P.Full);
        Need(q.body.floor<0,"in flight");
        var kept=R.Select(R.Mode.Reuse,q,origin,f,true,p,p);
        Need(kept.tookSuffix&&!kept.looked&&kept.attempted,"independent reuse");
        var missing=new P.Report();
        var alternative=R.Select(R.Mode.Tape,q,origin,f,true,missing,missing);
        Need(alternative.tookSuffix&&alternative.looked,"fallback to rechecked route");
        var readout=q;readout.held=q.held==2?1:2;
        Need(R.Test(readout,origin,f,true,true).reasons==R.Reason.Readback,"readback");
        var unknown=q;unknown.known=false;
        Need(R.Test(unknown,origin,f,true,true).reasons==R.Reason.Unknown,"missing warnings");
        var off=q;off.goalX+=.1f;
        Need(R.Test(off,origin,f,false,true).reasons==R.Reason.Target,"changed objective");
        Need(R.Test(q,origin,f,false,false).reasons==R.Reason.Context,"changed context");
        var row=R.Test(off,origin,f,true,true,true);
        Need(row.eligible!=null,"stationary aim, moving goal");
        Need(row.eligible.score==row.eligible.baseCost+
             Math.Abs(off.goalX-row.eligible.landed.x)/off.model.walk,"new continuation price");
        Need(row.eligible.score!=R.Test(q,origin,f,true,true,false).eligible.score,"old price rejected");
        var other=off;other.originalX+=.04f;
        Need(R.Test(other,origin,f,true,true,true).reasons==R.Reason.Target,"revised landing invalidates");
        Need(R.Test(off,origin,f,true,false,true).reasons==R.Reason.Context,"a track cannot repair missing context");
        other=off;other.held=q.held==2?1:2;
        Need(R.Test(other,origin,f,false,true,true).reasons==R.Reason.Readback,"a track cannot repair missing input");
        var up=q;up.body.y+=2f;
        Need((R.Test(up,origin,f,true,true).reasons&R.Reason.Late)!=0,"strict deadline");
        Need(R.Test(up,origin,f,false,true).eligible!=null,"feedback on corrected pose");
        var down=q;down.body.y=.25f;down.body.vy=-.5f;
        Need((R.Test(down,origin,f,true,true).reasons&R.Reason.Early)!=0,"unexpected contact");
        var threat=q;
        threat.warnings=new JointHorizon();
        threat.warnings.Add(new JointHorizon.Exposure{x=0,y=1,w=50,h=50,start=1,end=1});
        threat.goalX+=.4f;
        Need((R.Test(threat,origin,f,true,true,true).reasons&R.Reason.Threat)!=0,"moving target hides no threat");
        threat.goalX=q.goalX;
        foreach(bool tape in new[]{true,false})
            Need((R.Test(threat,origin,f,tape,true).reasons&R.Reason.Threat)!=0,"new threat");
        var power=q;power.jump=false;power.dash=false;var saved=f.plan;
        f.plan.jump=5;f.plan.dash=11;
        Need(R.Test(power,origin,f,true,true).reasons==(R.Reason.MissingJump|R.Reason.MissingDash),"resources");
        f.plan=saved;
        int verified=0;
        var random=new Random(83411);
        for(int j=0;j<105;j++){
            var input=State();
            input.body.x=(float)(random.NextDouble()*10-5);
            input.body.y=(float)(random.NextDouble()*5+1);
            input.body.vy=(float)(random.NextDouble()*.5-.15);
            input.jump=j%2==0;input.dash=j%3==0;
            input.goalX=(float)(random.NextDouble()*14-7);
            var prev=P.Evaluate(input,P.Full).selected;
            if(prev==null||prev.first>2||prev.time<2)continue;
            var live=Next(input,prev);
            var result=R.Test(live,input,prev,true,true);
            Need(result.reasons==R.Reason.None&&result.eligible!=null,"exact state renewal");
            var s=result.eligible;
            Need(s.time+1==prev.time&&s.support==prev.support,"remaining length");
            for(int step=0;step<s.time;step++)
                Need(s.motion[step]==prev.motion[step+1]&&s.px[step]==prev.px[step+1]&&s.py[step]==prev.py[step+1],"frozen tape");
            verified++;
        }
        Need(verified>=65,"number checked");
    }
    public static int Main(){
        try{Check();Console.WriteLine("PASS "+n+" checks");return 0;}
        catch(Exception ex){Console.Error.WriteLine(ex.Message);return 1;}
    }
}
