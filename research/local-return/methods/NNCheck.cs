using System;
using System.IO;
using System.Globalization;
using System.Web.Script.Serialization;
// Standalone check of inference arithmetic and guard pricing, not a game.
namespace SkulGym {
    internal class State {
        internal int frame,room,enemyCount;
        internal bool blocked,dialogue,dashReady,evasion,invulnerability,cleared;
        internal string actionType;
        internal float hp,maxHp,taken,shield,expectedStrike,impactOffset,predictedLoss,dodgeLead,forecastDelay;
    }
    internal static partial class Pilot {
        internal static float SpareLife(State s){return 0;}
        internal static int DodgeSpan(State s){return 15;}
    }
    internal static class DecisionStudy {
        internal static bool gate;
        internal static void Price(float gain,float cost,bool veto,float a,float b){}
    }
    internal static class CheckNn {
        static int checks;
        static void Require(bool b){checks++;if(!b)throw new Exception("fixture "+checks);}
        static void Main(string[] args){
            var rng=new Random(1401);
            for(int i=0;i<25000;i++){
                float g0,k0,g1,k1;
                float center=(float)rng.NextDouble(),later=(float)rng.NextDouble();
                float barrier=(float)rng.NextDouble()*16,sev=1+(float)rng.NextDouble()*24;
                float chance=(float)rng.NextDouble(),pressure=.02f*(float)rng.NextDouble();
                float budget=(float)rng.NextDouble();
                bool up=(i%2)==1,sw=(i%3)==1;
                bool old=GuardPrice.Keep(center,later,sev,barrier,chance,pressure,14,budget,up,sw,out g0,out k0);
                bool high=GuardPrice.Keep(center,later,sev+1,barrier,chance,pressure,14,budget,up,sw,out g1,out k1);
                Require(!old||high);Require(g1>=g0&&k1==k0);
                bool prices=GuardPrice.Keep(center,later,sev,barrier,chance,pressure,14,1,true,sw,out g1,out k1);
                Require(!prices||old);Require(g1==g0&&k1>=k0);
                bool protected0=GuardPrice.Keep(center,later,sev,sev,chance,pressure,14,budget,up,sw,out g1,out k1);
                Require(!protected0&&g1==0);
                State s=new State{frame=i,room=2,enemyCount=1,hp=110,maxHp=140,shield=barrier};
                DecisionStudy.gate=false;Require(GuardPrice.Admit(s,center,later,up,32));
                DecisionStudy.gate=true;s.expectedStrike=.72f;s.impactOffset=2;
                Require(GuardPrice.Admit(s,center,later,up,32));
            }
            foreach(string file in args){
                var model=new JavaScriptSerializer().Deserialize<ForecastNet>(File.ReadAllText(file));
                Require(model.Ready());
                string fixture=Path.ChangeExtension(file,"rows");
                double max=0;int count=0;
                using(var bin=new BinaryReader(File.OpenRead(fixture))){
                    while(bin.BaseStream.Position<bin.BaseStream.Length){
                        var x=new float[64];var p=new float[4];
                        for(int j=0;j<x.Length;j++)x[j]=bin.ReadSingle();
                        model.Forward(x,p);
                        for(int j=0;j<4;j++){
                            float expected=bin.ReadSingle();
                            max=Math.Max(max,Math.Abs(p[j]-expected));Require(p[j]>=0&&p[j]<=1);
                        }
                        count++;
                    }
                }
                Require(count>=1000 && max<.00002);
                Console.WriteLine("PASS "+Path.GetFileName(file)+" cases "+count+" max "+max.ToString("G7",CultureInfo.InvariantCulture));
            }
            Console.WriteLine("Guard arithmetic and network parity checks "+checks);
        }
    }
}
