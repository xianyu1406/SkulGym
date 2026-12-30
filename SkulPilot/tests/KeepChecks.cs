using System;
using SkulGym;
using R=SkulGym.PlanRetention;
using P=SkulGym.AirCourse;
using M=SkulGym.MotionWorld;
using C=SkulGym.ContactPlanner;
using D=SkulGym.MotionFeedback.Dynamics;

internal static class KeepChecks {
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
    static void Check(){
        Need(R.Cost(0)==1&&R.Cost(18)==3&&R.Cost(34)==9,"charges");
        Need(!R.Prefer(true,true,2,2)&&!R.Prefer(true,true,2,3)&&R.Prefer(true,true,2,1),"strict prefer");
        Need(!R.Prefer(true,true,1,-1)&&R.Prefer(false,true,1,5),"fallback");
        var input=State();
        var original=R.Simulate(input,R.Mode.Fixed);
        Need(original.stop==R.End.Landed&&original.steps==original.firstArrival,"fixed path");
        input.warnings.Add(new JointHorizon.Exposure{x=0,y=2,w=30,h=30,start=1,end=1});
        foreach(R.Mode mode in Enum.GetValues(typeof(R.Mode))){
            var empty=R.Simulate(input,mode);
            Need(empty.stop==R.End.MissingInitial&&empty.steps==0,"no authorized route");
        }
        var timed=State();
        timed.warnings.Add(new JointHorizon.Exposure{x=0,y=2,w=30,h=30,start=1,end=1});
        timed.elapsed=1;
        Need(P.Evaluate(timed,P.Full).selected!=null,"expired warning not renewed");
        var random=new Random(6653);
        for(int j=0;j<45;j++){
            var q=State();
            q.body.x=(float)random.NextDouble()*4f-2f;
            q.body.y=.5f+4f*(float)random.NextDouble();
            q.body.vy=.36f*(float)random.NextDouble()-.18f;
            q.body.facing=(j%2==0?1:-1);q.held=j%3;
            q.goalX=(float)random.NextDouble()*3-1.5f;
            var old=R.Simulate(q,R.Mode.Fixed);
            foreach(R.Mode mode in new R.Mode[]{R.Mode.Carry,R.Mode.PeriodicCarry}){
                var run=R.Simulate(q,mode);
                Need(run.initial==old.initial&&run.firstKey==old.firstKey,"equal opening");
                Need(run.stop==R.End.Landed&&run.spent<=run.initial,"certified progress");
                double bound=run.initial;
                foreach(var step in run.rows){
                    Need(step.remaining<=bound&&step.after<=step.remaining-1&&step.after>=0,"bounded trace");
                    bound=step.after;
                }
            }
        }
    }
    public static int Main(){
        try{Check();Console.WriteLine("PASS "+n+" checks");return 0;}
        catch(Exception ex){Console.Error.WriteLine(ex.Message);return 1;}
    }
}
