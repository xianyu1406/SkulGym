using System;
using SkulGym;
using B=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;
using Link=SkulGym.ContactPlanner.Link;
using Deck=SkulGym.MotionWorld.Deck;

class LandingTimeCheck {
    static int n;
    static void Check(bool pass,string test){n++;if(!pass)throw new Exception(test+" "+n);}
    static MotionWorld World(float x,float[] blocks=null,float[] hazards=null) {
        return new MotionWorld(new[]{new Deck(x-1,x+1,0),new Deck(x-2,x+2,3),new Deck(x-1,x+1,6)},blocks,hazards);
    }
    static ContactPlanner.Continuation End(int id,float x,int time){
        return new ContactPlanner.Continuation{floor=id,x=x,ticks=time};
    }
    static void Case(float origin,int sign) {
        var d=D.Default;d.walk=.1f;
        var world=World(origin);
        var b=new B{x=origin,y=0,floor=0,width=.23f,height=1,airLeft=1,ignore=-1};
        var alternative=new ContactPlanner.Move{valid=true,arrival=origin,departure=origin,
            frames=40,edge=new Link(0,1,1,origin,origin,0,0),boost=-1};
        var p=new ContactPlanner(world,new[]{new Link[0],new Link[0],new Link[0]});
        Check(ContactPlanner.Duration(b,alternative,d)==40,"ticks");
        var extra=alternative;extra.departure=origin+.5f*sign;
        Check(ContactPlanner.Duration(b,extra,d)==45,"approach");
        var baseRoute=End(1,origin,40);
        Check(ContactPlanner.Advantage(world,b,d,alternative,40,baseRoute)==0,"tie");
        baseRoute.x=origin+sign*.9f;
        Check(ContactPlanner.Advantage(world,b,d,alternative,40,baseRoute)<0,"position matters");
        Check(ContactPlanner.Advantage(world,b,d,alternative,40,End(0,origin,30))==30,"paid return");
        Check(ContactPlanner.Advantage(world,b,d,alternative,40,End(2,origin,60))==ContactPlanner.UnknownTime,"no merge");
        var nearHazard=World(origin,null,new[]{origin-.1f,2.9f,origin+.1f,3.8f});
        Check(ContactPlanner.Advantage(nearHazard,b,d,alternative,40,baseRoute)==ContactPlanner.UnknownTime,"hazard");
        var wall=World(origin,new[]{2.9f,4.1f,origin+.5f*sign,3f});
        Check(ContactPlanner.Advantage(wall,b,d,alternative,40,baseRoute)==ContactPlanner.UnknownTime,"wall");
        var roof=World(origin,new[]{origin-1f,origin+1f,3.8f,-1f});
        Check(ContactPlanner.Advantage(roof,b,d,alternative,40,baseRoute)==ContactPlanner.UnknownTime,"ceiling");
        extra=alternative;extra.boost=6;
        Check(ContactPlanner.Advantage(world,b,d,extra,40,baseRoute)==ContactPlanner.UnknownTime,"dash preservation");
        for(int bits=0;bits<8;bits++){
            var bid=new ContactPlanner.LiftBid{changed=true,adjust=true,
                alternative=new ContactPlanner.Plan{first=alternative},
                leftEnd=End(1,origin,(bits&1)==0?39:41),
                midEnd=End(1,origin,(bits&2)==0?40:45),
                rightEnd=End(1,origin,(bits&4)==0?35:51)};
            var g=p.CompareTimes(b,d,ref bid);
            int ballots=(bits&1)+((bits>>1)&1)+((bits>>2)&1);
            Check(g.contrasted&&g.votes==ballots,"votes");
            Check(bid.changed==(ballots>=2)&&bid.adjust==bid.changed,"retain original when ambiguous");
        }
        var none=new ContactPlanner.LiftBid();
        Check(!p.CompareTimes(b,d,ref none).contrasted&&!none.adjust,"absent forecast");
    }
    static int Main(){
        foreach(float x in new[]{0f,-4f,7f,32f,-60f})foreach(int sign in new[]{1,-1})Case(x,sign);
        Console.WriteLine("Time alignment checks "+n);
        return 0;
    }
}