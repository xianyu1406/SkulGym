// Predict measured motion under a recorded input sequence. Future inputs
// condition this diagnostic only; no future state enters a prediction.
using System;
using System.Collections.Generic;
using System.IO;
using System.Globalization;
using SkulGym;
using D=SkulGym.MotionFeedback.Dynamics;
using Body=SkulGym.MotionWorld.Body;
class ReplayFlight {
    static int I(string s){return int.Parse(s,CultureInfo.InvariantCulture);}
    static float F(string s){return float.Parse(s,CultureInfo.InvariantCulture);}
    static string R(float f){return f.ToString("R",CultureInfo.InvariantCulture);}
    sealed class Geometry {
        internal readonly List<MotionWorld.Deck> decks=new List<MotionWorld.Deck>();
        internal readonly List<float> segments=new List<float>(),hazards=new List<float>();
        internal MotionWorld scene;
        internal int room;
        internal MotionWorld World(){
            if(scene==null)scene=new MotionWorld(decks.ToArray(),segments.ToArray(),hazards.ToArray());
            return scene;
        }
    }
    static Dictionary<int,Geometry> Load(string dir){
        var all=new Dictionary<int,Geometry>();
        using(var fi=new StreamReader(Path.Combine(dir,"geometry.tsv"))){
            fi.ReadLine();string row;
            while((row=fi.ReadLine())!=null){
                var a=row.Split('\t');int v=I(a[2]);Geometry g;
                if(!all.TryGetValue(v,out g))all[v]=g=new Geometry{room=I(a[1])};
                if(g.room!=I(a[1]))throw new InvalidDataException("version");
                if(a[3]=="spike"||a[3]=="segment"){
                    var z=a[3]=="segment"?g.segments:g.hazards;
                    for(int i=4;i<8;i++)z.Add(F(a[i]));
                }
            }
        }
        using(var fi=new StreamReader(Path.Combine(dir,"graph.tsv"))){
            fi.ReadLine();string row;
            while((row=fi.ReadLine())!=null){
                var a=row.Split('\t');if(a[3]!="ground")continue;
                var g=all[I(a[2])];
                if(g.room!=I(a[1])||g.decks.Count!=I(a[4]))throw new InvalidDataException("decks");
                int f=I(a[9]);g.decks.Add(new MotionWorld.Deck(F(a[6]),F(a[7]),F(a[8]),(f&1)!=0,(f&2)!=0,(f&4)!=0));
            }
        }
        return all;
    }
    struct Result {internal int floor,age;internal bool bump;internal float x,y;}
    static Result Forecast(Body b,MotionWorld scene,D d,byte[] tape,int t,int op){
        var r=new Result{floor=-1,age=-1};bool away=false;int support=b.floor;
        for(int i=t;i<Math.Min(t+141,tape.Length/4);i++){
            int mask=BitConverter.ToInt32(tape,i*4);
            scene.Step(ref b,d,mask);
            if(b.ceiling)r.bump=true;
            if(b.floor!=support)away=true;
            if(away&&b.floor>=0){
                r.floor=b.floor;r.age=i-t+1;r.x=b.x;r.y=b.y;
                break;
            }
            if(op==1&&i-t>8&&!away)break;
        }
        return r;
    }
    public static int Main(string[] args){
        CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
        string dir=args[0];var all=Load(dir);
        var tape=File.ReadAllBytes(Path.Combine(dir,"actions.bin"));
        var history=new MotionFeedback();
        using(var f=new StreamReader(Path.Combine(dir,"steering.tsv"))){
            string[] h=f.ReadLine().Split('\t');
            if(h.Length<55||h[54]!="shownHp"||h[43]!="actorReady"||h[28]!="movement"||h[36]!="head")throw new InvalidDataException("schema");
            Console.WriteLine("tick\troom\tversion\tform\tfrom\ttarget\top\tgroundSpeed\tairSpeed\tjumpSpeed\tgravity\tdashes\trawFloor\trawAge\trawBump\trawX\tfitFloor\tfitAge\tfitBump\tfitX");
            string row;
            while((row=f.ReadLine())!=null){
                var a=row.Split('\t');int t=I(a[0]),v=I(a[2]);int before=t>0?BitConverter.ToInt32(tape,(t-1)*4):0;
                var c=new MotorFrame{tick=t,room=I(a[1]),held=I(a[18]),heading=I(a[34]),form=a[36],
                    x=F(a[3]),y=F(a[4]),vx=F(a[5])/60f,vy=F(a[6])/60f,width=F(a[7]),height=F(a[8]),
                    surface=I(a[24]),air=I(a[38]),ground=a[9]=="1",wall=a[10]=="1"||a[11]=="1",
                    ceiling=a[12]=="1",dashing=a[14]=="1",ready=a[13]=="1",
                    valid=a[37]=="262143"&&a[42]=="0"&&a[43]=="1"&&F(a[54])>0};
                history.Observe(c,before);
                if(a[31]!="0"||a[20]!="1"||I(a[26])<0||I(a[28])<0||!c.ground||!c.valid||c.surface<0)continue;
                if(!all.ContainsKey(v)||all[v].room!=c.room||c.surface>=all[v].decks.Count)continue;
                var world=all[v].World();var b=MotionWorld.From(c);var d=history.Estimate();int op=I(a[28]);
                Result x=Forecast(b,world,D.Default,tape,t,op),y=Forecast(b,world,d,tape,t,op);
                Console.WriteLine(String.Join("\t",t,c.room,v,c.form,c.surface,I(a[27]),op,R(60*d.walk),R(60*d.air),
                  R(60*d.launch),R(3600*d.g),d.observedDash,x.floor,x.age,x.bump?1:0,R(x.x),y.floor,y.age,y.bump?1:0,R(y.x)));
            }
        }
        return 0;
    }
}
