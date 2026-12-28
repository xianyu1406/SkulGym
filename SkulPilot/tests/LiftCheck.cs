using System;
using SkulGym;
using B=SkulGym.MotionWorld.Body;
using Deck=SkulGym.MotionWorld.Deck;
using Link=SkulGym.ContactPlanner.Link;
using D=SkulGym.MotionFeedback.Dynamics;

class LiftCheck {
    static int n;
    static void Check(bool flag,string msg){
        n++;if(!flag)throw new Exception("check "+n+" "+msg);
    }
    static MotorFrame Base(int tick) {
        return new MotorFrame{form="a",tick=tick,room=1,x=0,y=1,valid=true,ground=true,width=.25f,height=1};
    }
    static void Observations() {
        for(int i=0;i<12;i++){
            var x=Base(1);var next=Base(2);next.ground=false;next.vy=.22f;next.y=1.22f;
            bool under=true;
            switch(i){
                case 0: next.tick=4;break;
                case 1: next.form="b";break;
                case 2: next.dashing=true;break;
                case 3: x.valid=false;break;
                case 4: under=false;break;
                case 5: next.ceiling=true;break;
                case 6: next.held=16;break;
                case 7: next.room=2;break;
                case 8: next.vy=0;break;
                case 9: x.ground=false;break;
                case 10: next.held=2;break;
            }
            var sense=new ImpulseFeedback();
            sense.Observe(x,under,0);sense.Observe(next,false,i==6?16:0);
            Check(sense.profile.Count==(i==11?1:0),"observability");
            sense.Observe(Base(0),true,0);
            Check(sense.profile.Count==0,"reset");
        }
        var h=new LiftProfile();
        float vy,dy;int own;
        Check(!h.Read("actor",out vy,out dy,out own),"no measurement");
        h.Add("actor",.3f,.27f);h.Add("other",.22f,.18f);h.Add("other",.11f,.09f);
        Check(h.Read("actor",out vy,out dy,out own)&&own==1&&vy==.3f&&dy==.27f,"local");
        Check(h.Read("third",out vy,out dy,out own)&&own==0&&vy==.22f&&dy==.18f,"transfer");
        h.Add("",1,1);h.Add("q",float.NaN,.34f);h.Add("q",.1f,float.PositiveInfinity);
        Check(h.Count==3,"finite measurements");
    }
    static void Route(float x,int sign,bool detour) {
        float landing=x+3*sign;
        var world=new MotionWorld(new[]{new Deck(x-2,x+2,0),new Deck(x-.6f,x+.6f,.5f,true,true),
            new Deck(landing-1,landing+1,2,true),new Deck(x-1,x+1,4.3f,true)},null,null);
        var graph=new[]{
            new[]{new Link(0,1,1,x,x,0,0),new Link(0,2,1,x+sign,landing,12,1)},
            new[]{new Link(1,3,4,x,x,0,0),new Link(1,2,4,x,landing,4,1)},
            new[]{new Link(2,3,1,landing,x,0,0)},new Link[0]};
        if(!detour)graph[0]=new[]{graph[0][0]};
        var d=D.Default;
        var body=new B{floor=0,x=x,y=0,width=.25f,height=1,ignore=-1,airLeft=1};
        var planner=new ContactPlanner(world,graph);
        var h=new LiftProfile();
        var empty=planner.Preview(body,3,x,d,"z",h,null);
        Check(!empty.inspected&&!empty.changed,"abstain");
        var prior=planner.Fork(true).Solve(body,3,x,d);
        Check(prior.first.valid&&prior.first.edge.target==1&&prior.boundary,"initial");
        h.Add("x",.14f,.14f);
        var q=planner.Preview(body,3,x,d,"z",h,null);
        Check(q.exposed&&q.samples==1&&q.within==0,"real projection");
        Check(q.steps<=90000,"bounded steps");
        Check(q.original.Equals(prior)&&graph[1][0].price==0,"no writes");
        Check(q.left==2&&q.middle==2&&q.right==2&&q.addition>0,"unreachable promised height");
        Check(q.adjust&&q.changed==detour,"alternative");
        planner.ChangeQuote(q,true);
        var second=planner.Fork(true).Solve(body,3,x,d);
        planner.ChangeQuote(q,false);
        Check(second.Equals(q.alternative),"repeat bid");
        Check(graph[1][0].price==0&&planner.Fork(true).Solve(body,3,x,d).Equals(prior),"reversible");
        Check(planner.Trained==0&&planner.Deferred==0&&planner.handoff.Changes==0,"observation isolation");
        Check(second.first.edge.target==(detour?2:1),"preserve only exit");
        h.Clear();h.Add("z",.33f,.33f);
        var direct=planner.Preview(body,3,x,d,"z",h,null);
        Check(direct.within==1&&direct.addition==0&&!direct.changed,"available transfer");
    }
    static int Main(){
        Observations();
        foreach(float x in new[]{0f,8f,-10f,20f})foreach(int sign in new[]{-1,1})
            foreach(bool alternate in new[]{true,false})Route(x,sign,alternate);
        Console.WriteLine("Verified "+n+" lift checks");return 0;
    }
}
