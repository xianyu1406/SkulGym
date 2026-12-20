using System;
using System.IO;
using System.Web.Script.Serialization;
namespace SkulGym {
#pragma warning disable 0649
    class State {
        public float x,y,footX,footY,bodyHeight,halfWidth,vx,vy;
        public float[] enemies,enemyBoxes,projectiles;
        public bool grounded,wallLeft,wallRight;
        public string actionType;
        public int airJumpCount;
        public string[] enemyMotionClips;
    }
    class Sample {
        public State s;
        public float[] features;
        public double probability;
    }
    class Fixtures {
        public float[][] x;
        public float[] p;
    }
#pragma warning restore 0649
    public class RiskCheck {
        public static int Main(string[] args){
            var js=new JavaScriptSerializer();
            var net=js.Deserialize<RiskNetwork>(File.ReadAllText(args[0]));
            var set=js.Deserialize<Fixtures>(File.ReadAllText(args[1]));
            double error=0,feats=0,forward=0;
            int samples=0;
            for(int j=0;j<set.p.Length;j++)error=Math.Max(error,Math.Abs(net.Forward(set.x[j])-set.p[j]));
            float[] z=new float[32];
            if(args.Length>=3)foreach(var line in File.ReadLines(args[2])){
                var row=js.Deserialize<Sample>(line);
                Risk.Features(row.s,z);
                for(int i=0;i<32;i++)feats=Math.Max(feats,Math.Abs(row.features[i]-z[i]));
                forward=Math.Max(forward,Math.Abs(row.probability-net.Forward(z)));
                samples++;
            }
            Console.WriteLine(js.Serialize(new{fixtures=set.x.Length,network_error=error,observations=samples,feature_error=feats,probability_error=forward}));
            return error>0.00001||feats>0.00005||forward>0.0001?2:0;
        }
    }
}
