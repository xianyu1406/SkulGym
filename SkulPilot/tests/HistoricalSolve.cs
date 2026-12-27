// Recover a planning problem only from observable geometry, pose and prior
// motion. The paired outputs are NOT read here. See the separate scorer.
using System;
using System.IO;
using System.Globalization;
using System.Collections.Generic;
using SkulGym;
using Link=SkulGym.ContactPlanner.Link;
using Plan=SkulGym.ContactPlanner.Plan;
using D=SkulGym.MotionFeedback.Dynamics;

class HistoricalSolve {
    static int Int(string s){return int.Parse(s,CultureInfo.InvariantCulture);}
    static float Num(string s){return float.Parse(s,CultureInfo.InvariantCulture);}
    static string F(float f){return f.ToString("R",CultureInfo.InvariantCulture);}
    sealed class Stage {
        internal int room;
        internal List<MotionWorld.Deck> decks=new List<MotionWorld.Deck>();
        internal List<float> lines=new List<float>(),spikes=new List<float>();
        internal List<string[]> edges=new List<string[]>();
        internal ContactPlanner Create(bool costs,HandoffFeedback feedback) {
            var rows=new List<Link>[decks.Count];
            for(int i=0;i<rows.Length;i++)rows[i]=new List<Link>();
            foreach(string[] r in edges){
                int a=Int(r[4]),b=Int(r[5]),op=Int(r[9]);
                float from=Num(r[6]),to=Num(r[7]),rise=decks[b].y-decks[a].y;
                float nominal=Math.Abs(from-to)*.13f+(op==1?(rise>2.27f?.91f:.59f):.32f)+Math.Max(0,-rise)*.035f;
                float price=Math.Max(0,Num(r[10])-nominal)+Num(r[11])+(decks[b].harm?15:0);
                rows[a].Add(new Link(a,b,op,from,to,costs?60*Math.Max(0,price):0,rows[a].Count));
            }
            var graph=Array.ConvertAll(rows,r=>r.ToArray());
            var scene=new MotionWorld(decks.ToArray(),lines.ToArray(),spikes.ToArray());
            var planner=new ContactPlanner(scene,graph);
            feedback.CopyAppliedInto(planner.handoff);
            return planner;
        }
    }
    static Dictionary<int,Stage> Load(string dir) {
        var stages=new Dictionary<int,Stage>();
        using(var f=new StreamReader(Path.Combine(dir,"geometry.tsv"))){
            string line=f.ReadLine();
            while((line=f.ReadLine())!=null) {
                string[] a=line.Split('\t');int v=Int(a[2]);Stage g;
                if(!stages.TryGetValue(v,out g))stages[v]=g=new Stage{room=Int(a[1])};
                if(g.room!=Int(a[1]))throw new InvalidDataException("room");
                if(a[3]!="segment"&&a[3]!="spike")continue;
                var items=a[3]=="segment"?g.lines:g.spikes;
                for(int j=4;j<8;j++)items.Add(Num(a[j]));
            }
        }
        using(var f=new StreamReader(Path.Combine(dir,"graph.tsv"))){
            string line=f.ReadLine();
            while((line=f.ReadLine())!=null) {
                string[] a=line.Split('\t');Stage g=stages[Int(a[2])];
                if(g.room!=Int(a[1]))throw new InvalidDataException("graph");
                if(a[3]=="ground") {
                    if(g.decks.Count!=Int(a[4]))throw new InvalidDataException("support order");
                    int flags=Int(a[9]);
                    g.decks.Add(new MotionWorld.Deck(Num(a[6]),Num(a[7]),Num(a[8]),
                        (flags&1)!=0,(flags&2)!=0,(flags&4)!=0));
                }else if(a[3]=="move")g.edges.Add(a);
                else throw new InvalidDataException("category");
            }
        }
        return stages;
    }
    static string Code(Plan p){
        var m=p.first;
        return String.Join("\t",m.valid?m.edge.target:-1,m.valid?m.edge.op:-1,p.depth,
            F(m.departure),F(m.aim),m.delay,m.second,m.boost);
    }
    static void Run(string dir, string wanted) {
        var poses=new Dictionary<int,string[]>();
        using(var f=new StreamReader(wanted)){
            string line=f.ReadLine();
            if(line!="tick\troom\tfrom\tgoal\tgoalX\tx\ty")throw new InvalidDataException("observation only");
            while((line=f.ReadLine())!=null){
                var r=line.Split('\t');
                if(r.Length!=7)throw new InvalidDataException("selected columns");
                poses.Add(Int(r[0]),r);
            }
        }
        var stages=Load(dir);
        byte[] tape=File.ReadAllBytes(Path.Combine(dir,"actions.bin"));
        var estimate=new MotionFeedback();
        var feedback=new HandoffFeedback();
        using(var f=new StreamReader(Path.Combine(dir,"steering.tsv"))){
            string line=f.ReadLine();string[] h=line.Split('\t'),last=null;
            int lift=Array.IndexOf(h,"launchModel"),proposed=Array.IndexOf(h,"proposedMask");
            if(lift<0||proposed<0||h[36]!="head"||h[26]!="source"||h[27]!="target"||
               h[18]!="held"||h[54]!="shownHp")throw new InvalidDataException("schema");
            int processed=0;
            while((line=f.ReadLine())!=null){
                var a=line.Split('\t');
                int t=Int(a[0]),room=Int(a[1]),version=Int(a[2]);
                int prior=t==0?0:BitConverter.ToInt32(tape,4*(t-1));
                var x=new MotorFrame{tick=t,room=room,form=a[36],held=Int(a[18]),heading=Int(a[34]),
                    x=Num(a[3]),y=Num(a[4]),vx=Num(a[5])/60f,vy=Num(a[6])/60f,width=Num(a[7]),height=Num(a[8]),
                    ground=a[9]=="1",ceiling=a[12]=="1",wall=a[10]=="1"||a[11]=="1",surface=Int(a[24]),
                    dashing=a[14]=="1",ready=a[13]=="1",air=Int(a[38]),valid=a[37]=="262143"&&a[42]=="0"&&
                    a[43]=="1"&&Num(a[54])>0&&Num(a[7])>.04f&&Num(a[8])>.2f};
                estimate.Observe(x,prior);
                bool same=last!=null&&last[1]==a[1]&&last[2]==a[2]&&last[36]==a[36];
                if(!same)feedback.Clear();
                if(feedback.Observing) {
                    bool valid=x.valid&&same&&x.held==prior&&Int(last[19])==prior&&Int(last[proposed])==prior&&(prior&~59)==0;
                    feedback.Advance(t,valid,x.surface,x.ground);
                }
                string[] request;
                if(poses.TryGetValue(t,out request)){
                    if(!x.valid||!x.ground||Int(request[1])!=room||Int(request[2])!=x.surface||
                       Num(request[5])!=x.x||Num(request[6])!=x.y)
                        throw new InvalidDataException("body mismatch");
                    int goal=Int(request[3]);float gx=Num(request[4]);
                    var body=MotionWorld.From(x);
                    var stage=stages[version];
                    if(stage.room!=room)throw new InvalidDataException("stage mismatch");
                    for(int k=0;k<4;k++){
                        var d=(k&1)==1?estimate.Estimate():D.Default;
                        var plan=stage.Create((k&2)!=0,feedback);
                        var other=plan.Fork(false);
                        var live=plan.Solve(body,goal,gx,d);
                        var alt=other.Solve(body,goal,gx,d);
                        Console.WriteLine(String.Join("\t",t,version,k,feedback.Changes,goal,F(gx),
                            F(d.walk),F(d.launch),Code(live),Code(alt),plan.steps,plan.shots,plan.Rerouted));
                    }
                    processed++;
                }
                // Prior commands are available for future predictions only.
                if(BitConverter.ToInt32(tape,t*4)!=Int(a[19]))throw new InvalidDataException("command");
                if(a[20]=="1")feedback.Goal(Int(a[25]));
                if(same&&a[lift]=="1"&&last[9]=="1"&&a[9]=="0"&&Int(last[0])+1==t&&last[26]==a[26]&&last[25]==a[25])
                    feedback.Begin(t,Int(a[26]),Int(a[25]),Int(last[27]),Int(a[27]));
                last=a;
                if(processed==poses.Count)break;
            }
            if(processed!=poses.Count)throw new InvalidDataException("missing observation");
        }
    }
    public static int Main(string[] args){
        CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
        Console.WriteLine("tick\tversion\tvariant\tmarks\tgoal\tgoalX\twalk\tlift\tto\top\tdepth\tlaunch\taim\tdelay\tjump\tdash\taltTo\taltOp\taltDepth\taltLaunch\taltAim\taltDelay\taltJump\taltDash\tsteps\tshots\tfiltered");
        Run(args[0],args[1]);return 0;
    }
}
