using System;
using System.IO;
using System.Collections.Generic;
using System.Web.Script.Serialization;
namespace SkulGym {
#pragma warning disable 0649
    internal static class RoleCheck {
        internal sealed class Test {
            public string current,next;
            public int grade,alternate;
            public HeadForecast.Scene scene;
            public float[] target;
        }
        static float Enumerate(ExchangePlanner.Estimate e,bool alt,int lockout,int steps,int dwell){
            if(steps<=0)return 0;
            float hold=(alt?e.stayB:e.stayA)+e.discount*Enumerate(e,alt,Math.Max(0,lockout-1),steps-1,dwell);
            if(lockout>0)return hold;
            float change=(alt?e.intoA:e.intoB)+e.discount*Enumerate(e,!alt,dwell-1,steps-1,dwell);
            return Math.Max(change,hold);
        }
        static float First(ExchangePlanner.Estimate e,int steps,int dwell,float cost){
            return e.intoB-cost+e.discount*Enumerate(e,true,dwell-1,steps-1,dwell)-
                (e.stayA+e.discount*Enumerate(e,false,0,steps-1,dwell));
        }
        static float Diff(HeadForecast.Outcome v,float[] targets,int i){
            return Math.Max(Math.Abs(v.gain-targets[i]),Math.Max(Math.Abs(v.hurt-targets[i+1]),Math.Abs(v.health-targets[i+2])));
        }
        public static void Main(string[] args){
            var json=new JavaScriptSerializer();
            var m=json.Deserialize<HeadForecast>(File.ReadAllText(args[0]));m.Validate();
            int cases=0,variants=0;float drift=0,error=0;
            var plan=new ExchangePlanner();
            foreach(var line in File.ReadLines(args[1])){
                var row=json.Deserialize<Test>(line);
                int a=m.Code(row.current),b=m.Code(row.next);var context=row.scene;
                if(row.target.Length!=12)throw new InvalidDataException();
                var x=m.Rate(a,row.grade,false,context);var y=m.Rate(b,row.alternate,false,context);
                var i=m.Rate(a,row.grade,true,context);var j=m.Rate(b,row.alternate,true,context);
                drift=Math.Max(drift,Math.Max(Diff(x,row.target,0),Diff(y,row.target,3)));
                drift=Math.Max(drift,Math.Max(Diff(i,row.target,6),Diff(j,row.target,9)));
                float s=context.scarcity;
                var e=new ExchangePlanner.Estimate{stayA=x.Reward(s),stayB=y.Reward(s),intoA=i.Reward(s),intoB=j.Reward(s),discount=.72f+(cases%6)*.04f};
                float cost=.053f*(cases%7);
                for(int dwell=1;dwell<=6;dwell++)for(int steps=1;steps<=10;steps++){
                    float found=plan.Advantage(e,dwell,steps,cost);
                    float brute=First(e,steps,dwell,cost);
                    if(float.IsNaN(found)||float.IsInfinity(found))throw new InvalidOperationException("Not finite");
                    error=Math.Max(error,Math.Abs(found-brute));
                    float high=plan.Advantage(e,dwell,steps,cost+1);
                    if(Math.Abs(found-high-1)>.00002f)throw new InvalidOperationException("sunk exchange expense");
                    variants++;
                }
                cases++;
            }
            Console.WriteLine(json.Serialize(new{cases=cases,searches=variants,features=drift,maxError=error}));
            if(cases<6||drift>.00003f||error>.00002f)throw new InvalidOperationException("role check");
        }
    }
#pragma warning restore 0649
}
