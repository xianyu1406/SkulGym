"""Compile an isolated route quote projection from the checked-in predictor.

Start with restore_observed_prefix.py's generated file, not paired results.
Pass 'off' or a caller-supplied local model. Nothing is fit or written back to it.
"""
from pathlib import Path
import hashlib,json,struct,sys,math
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def export_model(model,target):
 x=json.loads(model.read_bytes())
 keys=("version","width","hidden","members")
 if [x[k]for k in keys]!=[1,43,20,5]:raise ValueError("model version")
 with target.open("xb")as out:
  out.write(struct.pack("<iiii",*(x[k]for k in keys)))
  for k,n in zip(("mean","scale","a","b","c","d"),(43,43,4300,100,300,15),strict=True):
   a=x[k]
   if len(a)!=n or not all(map(math.isfinite,a)):raise ValueError(k)
   out.write(struct.pack("<"+"f"*n,*a))
 return sha(target)

def build(program,target,code):
 s=program.read_text(encoding="utf-8-sig")
 def patch(a,b):
  nonlocal s
  if s.count(a)!=1:raise ValueError(a)
  s=s.replace(a,b)
 nav=(code/"Navigation.cs").read_text(encoding="utf-8-sig")
 arc=(code/"ArcShape.cs").read_text(encoding="utf-8-sig")
 feature=arc[arc.index("internal static float Part("):arc.rindex("    }")]
 learned=nav[nav.index("float LearnedTravel(Hop candidate)"):nav.index("public void Refresh(State s)")]
 patch("class HistoricalSolve {","""class HistoricalSolve {
    static TransitModel forecast;
    static float walkSpeed;
    static string category;
    static float[] ReadArray(BinaryReader r,int n){
        float[] a=new float[n];for(int i=0;i<n;i++)a[i]=r.ReadSingle();return a;
    }
    static TransitModel Input(string file){
        using(var f=new BinaryReader(File.OpenRead(file))){
            var m=new TransitModel{version=f.ReadInt32(),width=f.ReadInt32(),hidden=f.ReadInt32(),members=f.ReadInt32(),
                mean=ReadArray(f,43),scale=ReadArray(f,43),a=ReadArray(f,4300),b=ReadArray(f,100),
                c=ReadArray(f,300),d=ReadArray(f,15)};
            m.Check();
            if(f.BaseStream.Position!=f.BaseStream.Length)throw new InvalidDataException("unexpected input");
            return m;
        }
    }""")
 patch("internal class Hop {internal Floor a,b;internal float from,to;internal int op;}", """
        internal class Hop {internal Floor a,b;internal float from,to,predictedTravel;internal int op,predictedAt=-1;}
        internal class State{internal float halfWidth,bodyHeight;internal string category;}
        internal static class Components{internal static int placement;}
        readonly bool search=true;
        readonly int revision=0;
        State actor;
        internal float Price(MotorFrame pose,int from,int to,float x,float u,int op){
            actor=new State{halfWidth=pose.width,bodyHeight=pose.height,category=category};
            return LearnedTravel(new Hop{a=floors[from],b=floors[to],from=x,to=u,op=op});
        }
        """+feature+learned)
 patch("Create(bool costs,HandoffFeedback feedback,bool exposure)","Create(bool costs,HandoffFeedback feedback,bool exposure,MotorFrame pose)")
 patch("stage.Create(true,feedback,(k&2)!=0)","stage.Create(true,feedback,(k&2)!=0,x)")
 patch("internal Costs(List<MotionWorld.Deck> decks,List<float> spike){","""readonly List<float[]> blocks=new List<float[]>();
        internal Costs(List<MotionWorld.Deck> decks,List<float> spike,List<float> v){
            for(int i=0;i<v.Count;i+=4){
                if(v[i+3]==3||v[i+3]==-1)blocks.Add(new[]{v[i],v[i+1],v[i+2],v[i+3]});
            }""")
 patch("new Costs(decks,spikes)","new Costs(decks,spikes,lines)")
 patch("+Num(r[11])+(decks[b].harm?15:0);","+Num(r[11]);")
 patch("if(exposure)price+=risk.Evaluate(a,b,from,to,op);", """
                if(exposure)price+=risk.Evaluate(a,b,from,to,op);
                price+=risk.Price(pose,a,b,from,to,op);
                if(decks[b].harm)price+=15;""")
 patch("Run(args[0],args[1]);return 0;", """category=args[2];walkSpeed=Num(args[3]);
        if(args[4]!="off")forecast=Input(args[4]);
        Run(args[0],args[1]);return 0;""")
 if "route_pair.tsv"in s:raise ValueError("input boundary")
 if target.suffix!=".cs":raise ValueError("new file required")
 with target.open("x",encoding="utf8",newline="\n")as out:out.write(s)
 return sha(target)
if __name__=="__main__":
 ref=Path(__file__).resolve().parent.parent
 src,output,values=map(Path,sys.argv[1:])
 print(build(src,output,ref/"src"))
 print(export_model(ref/"models/traverse.json",values))