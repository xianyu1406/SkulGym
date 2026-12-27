using System;
using SkulGym;
using Platform=SkulGym.MotionWorld.Deck;
using Body=SkulGym.MotionWorld.Body;
using Link=SkulGym.ContactPlanner.Link;
using Dynamics=SkulGym.MotionFeedback.Dynamics;
class CheckContact {
    static int n;
    static void Check(bool q,string msg){
        if(!q)throw new Exception(msg+" at check "+n);
        n++;
    }
    static Body Start(float x=0,float y=0,int id=0){
        return new Body{x=x,y=y,width=.3f,height=1,floor=id,airLeft=1,canDash=true,facing=1,ignore=-1};
    }
    static void Flight(int orientation,float offset){
        var d=Dynamics.Default;var b=Start(offset);
        var decks=new[]{new Platform(offset-1.4f,offset+1.4f,0),
            new Platform(offset+3*orientation-1.3f,offset+3*orientation+1.3f,2.1f,true),
            new Platform(offset+3*orientation-1.4f,offset+3*orientation+1.4f,5.4f,true)};
        var sim=new MotionWorld(decks,null,null);
        Link[][] edges={new[]{new Link(0,1,1,offset+orientation,offset+2.5f*orientation,0,0)},
            new[]{new Link(1,2,1,offset+3*orientation,offset+3*orientation,0,1)},new Link[0]};
        var p=new ContactPlanner(sim,edges);
        var z=p.Solve(b,2,offset+3*orientation,d);
        Check(z.complete&&z.depth==2&&z.first.valid,"chain");
        var m=z.first;
        b.x=m.departure;
        for(int t=0;t<m.frames;t++){
            if(t==7){
                b.x-=orientation*.32f;
                Check(p.Repair(b,t,d,ref m),"suffix replanned");
            }
            sim.Step(ref b,d,ContactPlanner.Keys(b,m,t,d));
        }
        Check(b.floor==1,"first landing");
        var r=p.Solve(b,2,offset+3*orientation,d);
        Check(r.complete&&r.first.second>=0,"vertical jump");
        b.x=r.first.departure;
        for(int t=0;t<r.first.frames;t++)sim.Step(ref b,d,ContactPlanner.Keys(b,r.first,t,d));
        Check(b.floor==2,"final landing");
        Check(!p.Solve(b,2,0,d).first.valid,"already on goal");
    }
    static void LowCeiling(){
        var d=Dynamics.Default;var b=Start();
        var decks=new[]{new Platform(-4,4,0),new Platform(-3,1,3.7f,true),
                         new Platform(2,4,2.4f,true),new Platform(2,4,4.9f,true)};
        // Short graph edge to 1 hits a low ceiling; 2 supports a longer approach.
        var sim=new MotionWorld(decks,new float[]{-5,1.6f,2,-1},null);
        Link[][] edges={new[]{new Link(0,1,1,0,0,0,0),new Link(0,2,1,3,3,5,1)},
            new[]{new Link(1,3,1,.7f,2.5f,0,2)},new[]{new Link(2,3,1,3,3,0,3)},new Link[0]};
        var p=new ContactPlanner(sim,edges);
        var z=p.Solve(b,3,3,d);
        Check(z.first.valid&&z.first.edge.target==2,"reject blocked ascent");
        Check(z.depth==2&&z.complete&&p.rejected>=1&&p.ceilings>0,"two steps");
        Check(!p.Solve(b,3,3,d,3,1).first.valid&&p.steps==1,"bounded");
        Check(!p.Solve(b,-1,3,d).first.valid,"bad destination");
        b.floor=-1;
        Check(!p.Solve(b,2,3,d).first.valid,"airborne");
    }
    static void Fall(){
        var d=Dynamics.Default;var b=Start(0,6);
        var decks=new[]{new Platform(-2,2,6,true),new Platform(-3,3,3,true),new Platform(-4,4,0)};
        var sim=new MotionWorld(decks,null,null);
        Link[][] edges={new[]{new Link(0,2,2,0,0,0,1),new Link(0,1,2,0,0,0,2)},
            new[]{new Link(1,2,2,0,0,0,3)},new Link[0]};
        var p=new ContactPlanner(sim,edges);
        var z=p.Solve(b,2,0,d);
        Check(z.complete&&z.depth==2&&z.first.edge.target==1,"intermediate support");
        Check(ContactPlanner.Keys(b,z.first,0,d)==24,"descend");
        for(int i=0;i<z.first.frames;i++)sim.Step(ref b,d,ContactPlanner.Keys(b,z.first,i,d));
        Check(b.floor==1,"landed on intervening platform");
        b=Start(1.89f,6);
        decks[0]=new Platform(-2,2,6);
        edges[0]=new[]{new Link(0,1,3,1.89f,2.76f,0,8)};
        z=p.Solve(b,1,2.8f,d);Check(z.complete&&z.first.edge.op==3,"walk off");
        Check(ContactPlanner.Keys(b,z.first,0,d)==2,"right");
        b=Start();b.facing=-1;
        sim.Step(ref b,d,34);
        Check(b.x<0&&b.boosted&&!b.canDash,"dash uses prior heading");
    }
    static void Surface(){
        var b=Start();
        var world=new MotionWorld(new[]{new Platform(-1,1,0)},new float[]{0,5,.45f,3},new float[]{-.25f,0,.25f,1});
        Check(world.Exposed(b),"hazard overlap");Check(!world.CanWalk(0,0,.5f,b.width,b.height),"wall");
        var d=Dynamics.Default;
        for(int i=0;i<5;i++)world.Step(ref b,d,2);
        Check(b.x<.16f&&b.wall,"horizontal clearance");
        var other=Start(0,0);world.Step(ref other,d,24);
        Check(other.launched&&!other.dropped,"solid floor cannot be passed through");
    }
    static void Corridor(){
        var d=Dynamics.Default;
        var b=Start();
        var decks=new[]{new Platform(-2,2,0),new Platform(-2,2,2,true),
            new Platform(-2,2,4,true),new Platform(-2,2,6,true),new Platform(-2,2,8,true)};
        var sim=new MotionWorld(decks,null,null);
        Link[][] edges={new[]{new Link(0,1,1,0,0,0,0)},
             new[]{new Link(1,2,1,0,0,0,1),new Link(1,0,2,0,0,0,2)},
             new[]{new Link(2,1,2,0,0,0,3),new Link(2,3,1,0,0,0,4)},
             new[]{new Link(3,4,1,0,0,0,5)},new Link[0]};
        var p=new ContactPlanner(sim,edges);
        for(int i=0;i<4;i++){
            var r=p.Solve(b,4,0,d);
            Check(r.first.valid&&r.first.edge.target==i+1,"advance");
            Check(r.depth==Math.Min(4-i,3)&&r.complete==(i>0),"finite prefix");
            b.x=r.first.departure;
            for(int t=0;t<r.first.frames;t++)sim.Step(ref b,d,ContactPlanner.Keys(b,r.first,t,d));
            Check(b.floor==i+1,"measured support");
        }
        b=Start(0,4,2);
        Check(p.Solve(b,0,0,d).first.edge.target==1,"new goal can backtrack");
        p.Release();
        Check(!p.Solve(b,4,0,d,0).first.valid,"no horizon");
    }
    static void External(){
        foreach(int dir in new int[]{-1,1})foreach(float origin in new float[]{-11,0,80}){
            var d=Dynamics.Default;
            var decks=new[]{new Platform(origin-3,origin+3,0),
               new Platform(origin-.55f,origin+.55f,.45f,true,true),
               new Platform(origin+2.5f*dir-.8f,origin+2.5f*dir+.8f,7.4f)};
            var sim=new MotionWorld(decks,null,null);
            Link[][] edges={new[]{new Link(0,1,1,origin,origin,0,0)},
                new[]{new Link(1,2,4,origin,origin+2.5f*dir,0,1)},new Link[0]};
            var p=new ContactPlanner(sim,edges);
            var b=Start(origin-.5f*dir);
            var r=p.Solve(b,2,origin+2.5f*dir,d);
            Check(r.boundary&&r.depth==1&&r.first.valid&&!r.complete,"terminate prediction on external contact");
            b.x=r.first.departure;
            for(int j=0;j<r.first.frames;j++)sim.Step(ref b,d,ContactPlanner.Keys(b,r.first,j,d));
            Check(b.floor==1,"land on external support");
            var pass=p.Solve(b,2,origin+2.5f*dir,d);
            Check(pass.boundary&&!pass.complete&&!pass.first.valid&&pass.depth==0,"no invented bounce");
            edges[1]=new Link[0];
            var none=p.Solve(Start(origin),2,origin+2.5f*dir,d);
            Check(!none.first.valid&&!none.boundary,"no phantom connection");
        }
    }
    public static int Main(){
        for(int i=0;i<9;i++){Flight(1,i*5.13f-19);Flight(-1,i*3.77f+5);}
        Fall();Surface();LowCeiling();Corridor();External();
        Console.WriteLine("contact checks passed "+n);
        return 0;
    }
}
