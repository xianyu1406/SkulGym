using System;
using SkulGym;
using M=SkulGym.MotionWorld;
using D=SkulGym.MotionFeedback.Dynamics;
using A=SkulGym.AirCourse;
using C=SkulGym.ContactPlanner;

public static class AirCourseCases {
    static int checks;
    static void Need(bool value,string msg){
        if(!value)throw new InvalidOperationException(msg);
        checks++;
    }
    static A.Observation Demo(){
        var d=D.Default;d.observedDash=1;
        return new A.Observation{
            world=new M(new M.Deck[]{new M.Deck(-7,7,0)},null,null),
            links=new C.Link[][]{new C.Link[0]},warnings=new JointHorizon(),original=0,goal=0,
            originalX=3f,goalX=1f,model=d,known=true,jump=true,dash=true,held=2,
            body=new M.Body{x=0,y=2,vy=.04f,width=.34f,height=1f,facing=1,floor=-1,
                        airLeft=1,canDash=true,ignore=-1}
        };
    }
    static void EqualsSet(A.Report first,A.Report second){
        Need(first.options.Count<=second.options.Count,"nested");
        for(int i=0;i<first.options.Count;i++){
            var x=first.options[i];var y=second.options[i];
            Need(x.plan.Equals(y.plan)&&x.time==y.time&&x.roof==y.roof&&x.wall==y.wall&&
                 x.support==y.support&&x.landed.Equals(y.landed),"unchanged motion");
        }
    }
    static void Route(A.Report r,int level){
        Need(r.options.Count<=150&&r.checks<=4&&r.simulations+r.groundWork<=36000,"work bound");
        foreach(var v in r.options){
            if(level==0)Need(!v.jump&&!v.dash,"direct only");
            if(level==1)Need(!v.dash,"no boost");
            if(v.complete)Need(v.checkedRoute&&A.Viable(v,r.known)&&!v.limited,"route evidence");
            if(v.time>0)Need(v.first==v.motion[0],"actual start");
        }
        if(r.selected!=null){
            Need(r.selected.complete&&r.known,"accepted");
            foreach(var v in r.options)Need(!v.complete||v.score>=r.selected.score,"rank");
        }
    }
    public static int Main(){
        try { Validate(); return 0; }
        catch(Exception ex){Console.Error.WriteLine(ex.Message);return 1;}
    }
    static void Validate(){
        var input=Demo();
        var a=A.Evaluate(input,0);
        var b=A.Evaluate(input,1);
        var c=A.Evaluate(input,2);
        Route(a,0);Route(b,1);Route(c,2);
        EqualsSet(a,b);EqualsSet(b,c);
        Need(a.selected!=null&&a.selected.support==0&&a.selected.time>0,"safe floor");
        Need(c.options.Exists(m=>m.jump)&&c.options.Exists(m=>m.dash),"action availability");
        var none=Demo();none.known=false;none.warnings=null;
        Need(A.Evaluate(none,2).selected==null,"unmeasured risk");
        var danger=Demo();
        danger.warnings.Add(new JointHorizon.Exposure{w=30,h=30,x=0,y=0,start=1,end=1});
        Need(A.Evaluate(danger,2).selected==null,"explicit warning");
        var blocked=Demo();
        blocked.world=new M(new M.Deck[]{new M.Deck(-7,7,0,false,false,true)},null,null);
        Need(A.Evaluate(blocked,2).selected==null,"unsafe floor");
        blocked.world=new M(new M.Deck[]{new M.Deck(-7,7,0,false,true,false)},null,null);
        Need(A.Evaluate(blocked,2).selected==null,"do not guess a spring");
        var denied=Demo();denied.jump=false;denied.dash=false;
        var locked=A.Evaluate(denied,2);
        Need(locked.options.Count==a.options.Count,"no extra resource");
        var turned=Demo();turned.held=1;
        Need(!A.Evaluate(turned,2).options.Exists(x=>x.first>=0&&(x.first&32)!=0),"held movement and facing differ");
        var cold=Demo();cold.model.observedDash=0;
        Need(!A.Evaluate(cold,2).options.Exists(x=>x.dash),"no impulse observations");
        var noRoute=Demo();
        noRoute.world=new M(new M.Deck[]{new M.Deck(-7,7,0),new M.Deck(90,95,15)},null,null);
        noRoute.links=new C.Link[][]{new C.Link[0],new C.Link[0]};
        noRoute.goal=1;noRoute.goalX=91;
        Need(A.Evaluate(noRoute,2).selected==null,"unreachable destination");
        var graph=Demo();
        graph.world=new M(new M.Deck[]{new M.Deck(-7,2,0),new M.Deck(3,7,0)},null,null);
        graph.goal=1;graph.goalX=5;
        graph.links=new C.Link[][]{new C.Link[]{new C.Link(0,1,1,1,4,0,0)},new C.Link[0]};
        var forward=A.Evaluate(graph,0);
        Need(forward.selected!=null&&forward.selected.depth==1,"land and continue");
        var rand=new Random(73);
        for(int i=0;i<80;i++){
            var q=Demo();
            q.body.y=1+6*(float)rand.NextDouble();
            q.body.x=2*(float)rand.NextDouble()-1;
            q.body.vy=.4f*(float)rand.NextDouble()-.2f;
            q.body.facing=i%2==0?1:-1;
            q.held=i%3;
            q.goalX=6-12*(float)rand.NextDouble();
            var x=A.Evaluate(q,0);var y=A.Evaluate(q,1);var z=A.Evaluate(q,2);
            Route(x,0);Route(y,1);Route(z,2);EqualsSet(x,y);EqualsSet(y,z);
            foreach(int p in new int[]{1,3,6}){
                q.preserve=p;q.incoming=i%3;
                var extra=A.Evaluate(q,2);
                Route(extra,2);
                foreach(var path in extra.options){
                    for(int j=0;j<Math.Min(p,path.time);j++)
                        Need(path.motion[j]==q.incoming,"protected prefix");
                    if(path.plan.jump>=0&&path.plan.jump<p||path.plan.dash>=0&&path.plan.dash<p)
                        Need(!A.Viable(path,true),"no retiming of forbidden input");
                }
            }
        }
        Console.WriteLine("PASS "+checks+" checks");
    }
}
