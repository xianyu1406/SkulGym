using System;
using System.IO;
using System.Globalization;
using SkulGym;
using Deck=SkulGym.MotionWorld.Deck;
using Link=SkulGym.ContactPlanner.Link;
using Body=SkulGym.MotionWorld.Body;
class HandoffCheck {
    static int n;
    static void Is(bool ok,string why){n++;if(!ok)throw new Exception(why+" "+n);}
    static void Check(){
        var h=new HandoffFeedback();
        h.Begin(9,1,4,5,3);
        Is(!h.Advance(10,true,-1,false)&&h.Observing,"in flight");
        h.Goal(6);Is(!h.Advance(11,true,3,true)&&!h.Observing,"goal changed");
        h.Begin(9,1,4,5,3);Is(!h.Advance(11,true,3,true),"gap");
        h.Begin(9,1,4,5,3);Is(!h.Advance(10,false,3,true),"another action");
        h.Begin(9,1,4,5,3);Is(!h.Advance(10,true,2,true),"unexpected outcome");
        h.Begin(9,1,4,5,3);Is(h.Advance(10,true,3,true),"measured");
        Is(h.Redirected(1,5,4)&&!h.Redirected(1,5,6)&&!h.Redirected(1,3,4),"scope");
        h.Begin(19,1,4,5,3);Is(!h.Advance(20,true,3,true)&&h.Changes==1,"idempotent");
        h.Begin(21,1,4,5,5);Is(h.Advance(22,true,5,true)&&!h.Redirected(1,5,4),"reopen");
        h.Begin(24,1,4,5,3);h.Clear();Is(!h.Advance(25,true,3,true)&&h.Changes==0,"actor");
    }
    static void Route(float x,int sign){
        var landing=x+3*sign;
        var world=new MotionWorld(new[]{
            new Deck(x-2,x+2,0),new Deck(x-.6f,x+.6f,.5f,true,true),
            new Deck(landing-1,landing+1,2,true),new Deck(x-1,x+1,4,true)},null,null);
        var graph=new[]{new[]{new Link(0,1,1,x,x,0,0),new Link(0,2,1,x+sign,landing,14,1)},
            new[]{new Link(1,3,4,x,x,0,0)},new[]{new Link(2,3,1,landing,x,0,0)},new Link[0]};
        var p=new ContactPlanner(world,graph);var d=MotionFeedback.Dynamics.Default;
        var b=new Body{floor=0,x=x,y=0,width=.25f,height=1,ignore=-1,airLeft=1};
        var z=p.Solve(b,3,x,d);
        Is(z.first.valid&&z.first.edge.target==1&&z.boundary,"initial corridor");
        p.handoff.Begin(0,1,3,3,0);Is(p.handoff.Advance(1,true,0,true),"redirected");
        var on=p.Fork(true);var off=p.Fork(false);
        z=p.Solve(b,3,x,d);
        Is(z.first.valid&&z.first.edge.target==2&&z.complete&&p.Rerouted>0,"route feedback");
        Is(z.Equals(on.Solve(b,3,x,d)),"same full plan");
        Is(off.Solve(b,3,x,d).first.edge.target==1,"redirect changed next support");
        Is(p.handoff.Changes==1&&off.handoff.Changes==0,"no shared writes");
        graph[0]=new[]{graph[0][0]};
        z=p.Solve(b,3,x,d);
        Is(z.first.valid&&z.first.edge.target==1&&z.boundary,"last resort remains available");
        p.ChangeActor();
        Is(p.handoff.Changes==0,"clear local memory");
    }
    static int I(string x){return int.Parse(x,CultureInfo.InvariantCulture);}
    static void Trace(string path){
        var h=new HandoffFeedback();string[] prev=null;
        using(var f=new StreamReader(path)){
            string[] key=f.ReadLine().Split('\t');
            Func<string,int> index=name=>Array.IndexOf(key,name);
            int launch=index("launchModel"),mask=index("proposedMask");
            if(launch<0||mask<0)throw new InvalidDataException("schema");
            string line;
            int total=0;
            while((line=f.ReadLine())!=null){
                var a=line.Split('\t');if(prev==null){prev=a;continue;}
                int t=I(a[0]);bool same=prev[1]==a[1]&&prev[2]==a[2]&&prev[36]==a[36];
                if(!same)h.Clear();
                if(h.Observing){
                    bool ok=same&&a[37]=="262143"&&a[42]=="0"&&a[43]=="1"&&a[18]==prev[19]&&
                        a[18]==prev[mask]&&(I(a[18])&~59)==0;
                    if(h.Advance(t,ok,I(a[24]),a[9]=="1")){
                        Console.WriteLine("observed at "+t+" zone "+a[1]+" accepted "+h.Accepted+" changes "+h.Changes);
                        total++;
                    }
                }
                if(a[20]=="1")h.Goal(I(a[25]));
                if(same&&a[launch]=="1"&&prev[9]=="1"&&a[9]=="0"&&I(prev[0])+1==t&&prev[26]==a[26]&&prev[25]==a[25])
                    h.Begin(t,I(a[26]),I(a[25]),I(prev[27]),I(a[27]));
                prev=a;
            }
            Console.WriteLine("recorded boundary changes "+total);
        }
    }
    public static int Main(string[] args){
        CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
        Check();foreach(float x in new[]{0f,7.5f,-11f})foreach(int sign in new[]{-1,1})Route(x,sign);
        Console.WriteLine("Handoff checks passed "+n);
        if(args.Length>0)Trace(args[0]);return 0;
    }
}
