"""Make a separate, purely offline projection that uses the original prefix and exposure functions."""
from pathlib import Path
import hashlib,sys

here=Path(__file__).resolve().parent
base=here/'HistoricalSolve.cs'
nav=here.parent/'src/Navigation.cs'
src=base.read_text(encoding='utf-8-sig')
navigation=nav.read_text(encoding='utf-8-sig')
def inject(a,b):
 global src
 if src.count(a)!=1:raise ValueError("different reference")
 src=src.replace(a,b)
# Copy exact method text only into a disposable standalone build. Never
# modify game inputs, the historical source file or any observed outputs.
def take(first,last):
 a=navigation.index(first)
 b=navigation.index(last,a)
 return navigation[a:b]
price=take('float ExposurePrice(Hop h){','float LostHere(Hop h){')
floor=take('internal sealed class Floor {','internal class Hop {')
inject('class HistoricalSolve {',"""
namespace SkulGym {
    internal sealed partial class ContactPlanner {
        internal void RestoreVisit(int src,int dst,float gx) { Prepare(src,dst,gx); }
    }
}
class HistoricalSolve {
    sealed class Costs {
        internal class Hop {internal Floor a,b;internal float from,to;internal int op;}
        internal Floor[] floors;
        float[] spikes;
        internal Costs(List<MotionWorld.Deck> decks,List<float> spike){
            floors=new Floor[decks.Count];spikes=spike.ToArray();
            for(int i=0;i<decks.Count;i++){
                var d=decks[i];
                floors[i]=new Floor{id=i,l=d.l,r=d.r,y=d.y,thin=d.thin,pad=d.pad,harm=d.harm};
            }
        }
        internal float Evaluate(int a,int b,float x,float u,int mode){
            var h=new Hop{a=floors[a],b=floors[b],from=x,to=u,op=mode};
            return ExposurePrice(h);
        }
        """+floor+price+"""
    }
    sealed class Visits {
        struct V {
            internal int a,b;
            internal float x;
        }
        readonly List<V> previous=new List<V>();
        int lastCommand=-1;
        internal void Clear(){previous.Clear();lastCommand=-1;}
        internal void Prior(ContactPlanner plan,int now){
            if(now-lastCommand>160)return;
            foreach(var q in previous)plan.RestoreVisit(q.a,q.b,q.x);
        }
        internal void Update(string[] a,int stage,int current,int priorSource){
            int t=Int(a[0]);
            if(stage==1||stage==2||stage==5||stage==6){
                int from=stage>=5?priorSource:current;
                int goal=Int(a[25]);
                if((stage<5&&t-lastCommand>160)||from<0||goal<0||a[21]=="")previous.Clear();
                if(from>=0&&goal>=0&&a[21]!="")
                    previous.Add(new V{a=from,b=goal,x=Num(a[21])});
            }
            if(a[31]=="0"&&a[26]!="-1"&&a[63]=="1")lastCommand=-1;
            if(Int(a[62])>=0)lastCommand=t;
        }
    }
""")
inject('Create(bool costs,HandoffFeedback feedback) {','Create(bool costs,HandoffFeedback feedback,bool exposure) {\n            var risk=new Costs(decks,spikes);')
inject('rows[a].Add(new Link','if(exposure)price+=risk.Evaluate(a,b,from,to,op);\n                rows[a].Add(new Link')
inject('var estimate=new MotionFeedback();','var estimate=new MotionFeedback();var visits=new Visits();')
inject('if(lift<0||proposed<0', 'if(h[55]!="planStage"||h[62]!="proposedMask"||h[63]!="guided"||lift<0||proposed<0')
inject('if(!same)feedback.Clear();','if(!same){feedback.Clear();visits.Clear();}')
inject('var d=(k&1)==1?estimate.Estimate():D.Default;', 'var d=estimate.Estimate();')
inject('var plan=stage.Create((k&2)!=0,feedback);','var plan=stage.Create(true,feedback,(k&2)!=0);\n                        if((k&1)!=0)visits.Prior(plan,t);')
inject('last=a;', 'visits.Update(a,Int(a[55]),x.surface,Int(a[26]));\n                last=a;')
if 'route_pair.tsv' in src:raise ValueError('active target leakage')
dest=Path(sys.argv[1])
if dest.suffix!='.cs':raise ValueError('generated C# path')
with dest.open('x',encoding='utf8')as f:f.write(src)
for n in (base,nav,dest):
 print(n.name,hashlib.sha256(n.read_bytes()).hexdigest())
