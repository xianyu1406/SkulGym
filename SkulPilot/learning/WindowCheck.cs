using System;
using System.IO;
using System.Web.Script.Serialization;

namespace SkulGym {
class WindowCheck {
  static void Main(string[] args) {
    var obj=new JavaScriptSerializer().Deserialize<ImpactForecast>(File.ReadAllText(args[0]));
    obj.Prepare();
    float max=0;int cases=0;
    using(var input=new BinaryReader(File.OpenRead(args[1]))){
        while(input.BaseStream.Position<input.BaseStream.Length){
            var v=new float[79];var p=new float[6];var clock=new float[49];
            for(int i=0;i<v.Length;i++)v[i]=input.ReadSingle();
            obj.Estimate(v,p);
            for(int i=0;i<6;i++)max=Math.Max(max,Math.Abs(p[i]-input.ReadSingle()));
            obj.Clock(p,clock);for(int i=1;i<49;i++)if(clock[i]<clock[i-1]||clock[i]>1)throw new Exception("invalid probability");
            cases++;
        }
    }
    if(cases!=320||max>.00001)throw new Exception("model mismatch "+max);
    float delta;var a=new float[49];var b=new float[49];
    for(int i=0;i<49;i++){a[i]=i<17?0:.8f;b[i]=i<2?0:.9f;}
    if(ImpactForecast.Start(a,12,9,1,out delta)!=5||ImpactForecast.Start(b,12,9,1,out delta)!=0)throw new Exception("time coverage");
    var stat=new StatLine{form=1,product=1,point=2};
    stat.Change(3,.30,1);if(Math.Abs(stat.Final()-3.3)>1e-8)throw new Exception("add");
    stat.Change(3,.30,-1);stat.Change(2,1.30,1);if(Math.Abs(stat.Final()-3.9)>1e-8)throw new Exception("multiply");
    stat.Change(2,1.30,-1);if(Math.Abs(stat.Final()-3)>1e-8)throw new Exception("rollback");
    if(Math.Abs(EffectMath.Attack(new double[]{3,2,1.2,1.5,1.3,1.4},1)-(3+.2+.3)*1.4)>1e-7)throw new Exception("mixed channels");
    Console.WriteLine("Checked "+cases+" vectors, max "+max+", time coverage and stat deltas OK");
  }
}
}
