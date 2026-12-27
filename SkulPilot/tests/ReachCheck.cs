using System;
using SkulGym;
using Deck=SkulGym.MotionWorld.Deck;
using Body=SkulGym.MotionWorld.Body;
using Link=SkulGym.ContactPlanner.Link;

class ReachCheck {
    static int n;
    static void Must(bool ok,string note){n++;if(!ok)throw new Exception(note+" "+n);}
    static void Test(float offset,int direction){
        var dynamics=MotionFeedback.Dynamics.Default;
        var links=new[]{new[]{new Link(0,1,4,0,0,0,0),new Link(0,2,4,0,1.6f*direction,5,1)},
            new Link[0],new[]{new Link(2,0,1,1.6f*direction,0,0,0),new Link(2,3,1,1.6f*direction,2*direction,2,1)},
            new[]{new Link(3,1,1,2*direction,0,0,0)}};
        var memory=new ReachEvidence(links);
        var b=new Body{width=.29f,height=.91f,vy=.36f,airLeft=1,x=0,y=.36f+offset,
            floor=-1,extra=new float[]{.1f,.08f,.06f},ignore=-1};
        var limit=ReachEvidence.Envelope(b,dynamics);
        Must(limit>offset+8&&limit<offset+10.6f,"finite free height");
        memory.Bind(b,dynamics);
        memory.Result(0,0,limit+3,false,true);
        Must(!memory.Unlikely(0,0),"no measurement");
        memory.Takeoff(0,limit);
        memory.Result(0,0,limit+3,false,false);
        Must(!memory.Unlikely(0,0),"incomplete rollout");
        memory.Result(0,0,limit-.1f,false,true);
        Must(!memory.Unlikely(0,0),"reachable height");
        memory.Result(0,0,limit+3,false,true);
        Must(memory.Unlikely(0,0)&&!memory.Unlikely(0,1),"local evidence");
        memory.Takeoff(0,limit+4);
        Must(!memory.Unlikely(0,0),"larger impulse");
        memory.Result(0,0,limit+9,false,true);
        b.width+=.1f;memory.Bind(b,dynamics);
        Must(!memory.Unlikely(0,0),"new geometry");
        var x=1.6f*direction;
        var floors=new[]{new Deck(-.6f,.6f,offset,true,true),new Deck(-1,1,offset+11,true),
            new Deck(x-.7f,x+.7f,offset+4.4f,true),new Deck(x-.8f,x+.8f,offset+7.6f,true)};
        var world=new MotionWorld(floors,null,null);
        var planner=new ContactPlanner(world,links);
        var p=planner.Launch(b,0,1,0,dynamics);
        Must(planner.Deferred==1,"observed impossible direct ascent");
        Must(p.first.valid&&p.first.edge.target==2,"alternative landing");
        b.floor=2;b.x=x;b.y=floors[2].y;b.vy=0;b.extra=null;
        var continuation=planner.Solve(b,1,0,dynamics);
        Must(planner.Excluded>0,"transferred feedback");
        Must(continuation.first.valid&&continuation.first.edge.target==3&&continuation.complete,"alternate route");
        planner.ChangeActor();Must(planner.Deferred==0,"reset");
    }
    public static int Main(){
        foreach(float f in new[]{-12f,0f,60f})foreach(int direction in new[]{-1,1})Test(f,direction);
        Console.WriteLine("Reach checks passed "+n);return 0;
    }
}
