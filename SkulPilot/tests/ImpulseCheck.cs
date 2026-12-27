using System;
using System.Globalization;
using System.IO;
using System.Collections.Generic;
using SkulGym;
using Deck=SkulGym.MotionWorld.Deck;
using Body=SkulGym.MotionWorld.Body;
using Link=SkulGym.ContactPlanner.Link;

// Fully independent of the game runtime. Includes optional replay of real
// observations to discover unsupported routes before a native experiment.
class ImpulseCheck {
    static int n;
    static void Check(bool ok,string what){n++;if(!ok)throw new InvalidOperationException(what+" check "+n);}
    static void CheckProfile(){
        var model=new ImpulseFeedback();
        var b=new MotorFrame{tick=0,room=1,valid=true,ground=true,form="example",width=.28f,height=.92f};
        model.Observe(b,true,0);
        b.tick=1;b.ground=false;b.vy=.35f;b.y=.35f;
        model.Observe(b,false,0);
        Check(model.Age==0&&model.Count==0,"no future observation");
        b.tick++;b.vy=.34f;b.y+=.40f;model.Observe(b,false,0);
        Check(model.Age==1&&model.Count==1&&Math.Abs(model.residual[0]-.06)<.0001,"motion residual");
        b.tick++;b.ceiling=true;model.Observe(b,false,0);
        Check(model.Age<0&&model.residual[1]==0,"ceiling censors");
        b.tick++;b.ground=true;b.ceiling=false;b.y=0;model.Observe(b,true,0);
        b.tick++;b.ground=false;b.y=.35f;model.Observe(b,false,0);
        var live=MotionWorld.From(b);model.Apply(ref live);
        var world=new MotionWorld(new Deck[0],null,null);
        world.Step(ref live,MotionFeedback.Dynamics.Default,0);
        Check(Math.Abs(live.y-(b.y+b.vy-40f/3600+.06f))<.00001,"residual used on second step");
        b.tick++;b.held=16;model.Observe(b,false,16);Check(model.Age<0,"new command");
        b.tick=0;model.Observe(b,false,0);Check(model.Age<0&&model.Count==0,"episode reset");
    }
    static void Arc(float x,int orientation){
        var d=MotionFeedback.Dynamics.Default;
        float goal=x+1.2f*orientation;
        var platform=new[]{new Deck(x-.6f,x+.6f,0,true,true),new Deck(goal-.75f,goal+.75f,5.1f,true)};
        var links=new[]{new[]{new Link(0,1,4,x,goal,0,0)},new Link[0]};
        var world=new MotionWorld(platform,null,null);
        var p=new ContactPlanner(world,links);
        var b=new Body{x=x,y=.35f,floor=-1,vy=.36f,airLeft=1,width=.27f,height=.96f,ignore=-1};
        var initial=b;
        var r=p.Launch(b,0,1,goal,d);
        Check(r.first.valid&&r.complete&&p.steps<=18000,"rise");
        Check((ContactPlanner.Keys(b,r.first,0,d)&16)==0,"no fake jump");
        for(int i=0;i<r.first.frames;i++)world.Step(ref b,d,ContactPlanner.Keys(b,r.first,i,d));
        Check(b.floor==1,"lift landing");
        Check(!p.Launch(b,0,1,goal,d).first.valid,"must take off");
        var trapped=new ContactPlanner(new MotionWorld(platform,new[]{x-3,x+3,1.5f,-1},null),links);
        Check(!trapped.Launch(initial,0,1,goal,d).first.valid,"sealed ceiling");
        var narrow=new ContactPlanner(new MotionWorld(platform,new[]{x-.1f,x+.1f,4.5f,-1},null),links);
        Check(narrow.Launch(initial,0,1,goal,d).first.valid,"clear side corridor");
    }
    static int I(string v){return int.Parse(v,CultureInfo.InvariantCulture);}
    static float F(string v){return float.Parse(v,CultureInfo.InvariantCulture);}
    class Stage {
        public List<Deck> floors=new List<Deck>();
        public List<List<Link>> graph=new List<List<Link>>();
        public List<float> geometry=new List<float>();
        public MotionWorld world;
        public ContactPlanner planner;
        public void Build(){
            if(world!=null)return;
            var e=new Link[graph.Count][];
            for(int i=0;i<graph.Count;i++)e[i]=graph[i].ToArray();
            world=new MotionWorld(floors.ToArray(),geometry.ToArray(),null);
            planner=new ContactPlanner(world,e);
        }
    }
    static IEnumerable<string[]> Rows(string path){
        using(var f=new StreamReader(path)){
            f.ReadLine();string line;
            while((line=f.ReadLine())!=null)yield return line.Split('\t');
        }
    }
    static void Trace(string folder,bool compare){
        var scenes=new Dictionary<int,Stage>();
        foreach(var a in Rows(Path.Combine(folder,"geometry.tsv"))){
            int v=I(a[2]);if(!scenes.ContainsKey(v))scenes[v]=new Stage();
            if(a[3]=="segment")for(int j=4;j<8;j++)scenes[v].geometry.Add(F(a[j]));
        }
        foreach(var a in Rows(Path.Combine(folder,"graph.tsv"))){
            var s=scenes[I(a[2])];int f=I(a[4]),bits=I(a[9]);
            if(a[3]=="ground"){
                Check(f==s.floors.Count,"floor order");
                s.floors.Add(new Deck(F(a[6]),F(a[7]),F(a[8]),(bits&1)!=0,(bits&2)!=0,(bits&4)!=0));
                s.graph.Add(new List<Link>());
            }else s.graph[f].Add(new Link(f,I(a[5]),bits,F(a[6]),F(a[7]),F(a[10])*20,s.graph[f].Count));
        }
        var motor=new MotionFeedback();var lift=new ImpulseFeedback();
        MotorFrame previous=new MotorFrame();int previousButton=0;
        if(compare)Console.WriteLine("tick\troom\tfrom\tgoal\toriginal\tfresh\tupdated\tremaining\tavoided");
        else Console.WriteLine("tick\troom\tfrom\tgoal\tsamples\tchoice\testimate\tstartX\tlane\tdelay\tjump\ttoX\tsteps\tupper\tdefer\tskipped");
        foreach(var a in Rows(Path.Combine(folder,"steering.tsv"))){
            int version=I(a[2]);
            Stage field;bool has=scenes.TryGetValue(version,out field);
            var s=new MotorFrame{tick=I(a[0]),room=I(a[1]),form=a[36],ground=a[9]=="1",surface=I(a[24]),
                x=F(a[3]),y=F(a[4]),vy=F(a[6])/60f,vx=F(a[5])/60f,width=F(a[7]),height=F(a[8]),
                wall=a[10]=="1"||a[11]=="1",ceiling=a[12]=="1",dashing=a[14]=="1",air=I(a[38]),held=I(a[18]),heading=I(a[34]),ready=a[13]=="1",
                valid=a[37]=="262143"&&a[42]=="0"&&a[43]=="1"&&F(a[54])>0};
            bool supported=has&&s.ground&&s.surface>=0&&s.surface<field.floors.Count&&field.floors[s.surface].pad;
            lift.Observe(s,supported,previousButton);motor.Observe(s,previousButton);
            if(has&&lift.Age==0&&a[20]=="1"&&I(a[25])>=0&&previous.surface>=0&&previous.surface<field.floors.Count){
                field.Build();var b=MotionWorld.From(s);lift.Apply(ref b);
                var r=field.planner.Launch(b,previous.surface,I(a[25]),F(a[21]),motor.Estimate());
                var m=r.first;
                if(!compare)Console.WriteLine(String.Join("\t",s.tick,s.room,previous.surface,a[25],lift.Count,
                  m.valid?m.edge.target:-1,m.frames,s.x,m.lane,m.delay,m.second,m.aim,field.planner.steps,field.planner.Upper,field.planner.Deferred,field.planner.Excluded));
            }
            if(compare&&has&&field.planner!=null&&field.planner.Deferred>0&&s.valid&&s.ground&&
               s.surface>=0&&a[20]=="1"&&I(a[25])>=0&&a.Length>55&&(a[55]=="1"||a[55]=="2")){
                var arcs=new Link[field.graph.Count][];
                for(int i=0;i<arcs.Length;i++)arcs[i]=field.graph[i].ToArray();
                var fresh=new ContactPlanner(field.world,arcs);
                var b=MotionWorld.From(s);int goal=I(a[25]);
                float gx=F(a[21]);
                // Compare a common state with and without the stored launch observation.
                field.planner.Release();
                var old=fresh.Solve(b,goal,gx,motor.Estimate());
                var next=field.planner.Solve(b,goal,gx,motor.Estimate());
                Console.WriteLine(String.Join("\t",s.tick,s.room,s.surface,goal,a[57],
                    old.first.valid?old.first.edge.target:-1,next.first.valid?next.first.edge.target:-1,
                    field.planner.Deferred,field.planner.Excluded));
            }
            previous=s;previousButton=I(a[19]);
        }
    }
    public static int Main(string[] args){
        CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
        CheckProfile();
        foreach(float x in new[]{0f,23.5f,-7.3f}){
            Arc(x,-1);Arc(x,1);
        }
        if(args.Length>0)Trace(args[0],args.Length>1);else Console.WriteLine("Impulse checks passed "+n);
        return 0;
    }
}
