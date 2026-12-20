// Isolated interface fixture. The dynamic program, quote filters, utility and
// projection are the production classes. Only the game state, future scenarios
// and head-evolution function are supplied by the test.
using System;
namespace SkulGym {
    class State {
        public string[] objectNames={"HealthAuxiliaryEquipment/view"},stock={""},currency={"Bone"},tech={"HealthAuxiliaryEquipment"};
        public int[] prices={15};
        public int objectCount=1,stage=0,path=0;
        public float hp=100,maxHp=100,shield=0,physicalScale=2,magicScale=2;
        public bool visible=true;
    }
    static class ChannelHistory {public static double AttackShare{get{return .7;}}}
    static class FutureRanks {
        public static int sample=-1;
        public static int Draw(bool magnet,int chapter,int stage,int path,int horizon,int j){return sample;}
    }
    internal static partial class Pilot {
        static bool Has(string a,string b){return a!=null&&a.Contains(b);}
        static int Usable(State s,int i){return s.visible?1:0;}
        static int Chapter(State s){return 4;}
        static float SpareLife(State s){return 0;}
        struct Result {public int spent;public float gain;}
        class Evolutions {
            public int fee=100;
            public Result Solve(int balance){
                var p=new Result();
                if(balance>=fee){p.spent=fee;p.gain=45;}
                return p;
            }
        }
        static float BoneOpportunity(State s,Evolutions ranks,int before,int after,out string reason){
            reason="ranks alone";return ranks.Solve(after).gain-ranks.Solve(before).gain;
        }
        static int n;
        static void Must(bool valid,string note){n++;if(!valid)throw new Exception(note);}
        public static void Main(){
            var s=new State();var head=new Evolutions();string detail;
            Must(JointValue(s,head,69,79,out detail)==0,"unobserved quote");
            s.stock[0]="Tech|Damage|4|10|0.4|0.5";s.visible=false;
            equipmentBook.Observe(s);Must(JointValue(s,head,69,79,out detail)==0,"inactive prompt");
            s.visible=true;equipmentBook.Observe(s);
            float crossed=JointValue(s,head,69,79,out detail);
            Must(crossed>0&&detail.Contains("levels 4->5"),"new attainable level");
            Must(Math.Abs(JointValue(s,head,50,59,out detail))<.0001,"no fractional level");
            Must(JointValue(s,head,90,100,out detail)>0,"affordable awakening");
            s.tech=new string[0];
            Must(JointValue(s,head,69,79,out detail)==0,"unavailable technology");
            s.tech=new[]{"HealthAuxiliaryEquipment"};
            FutureRanks.sample=3;
            float stepped=JointValue(s,head,69,79,out detail);
            Must(Math.Abs(stepped-crossed)<.001,"shared earnings");
            FutureRanks.sample=7;
            Must(Math.Abs(JointValue(s,head,69,79,out detail)-crossed*.21)<.001,"income can remove marginal gain");
            FutureRanks.sample=-1;
            s.stock[0]="Tech|Damage|10|10|1.0";equipmentBook.Observe(s);
            Must(JointValue(s,head,69,79,out detail)==0,"saturated quote removed");
            s.stock[0]="Tech|Health|0|10|0|10";equipmentBook.Observe(s);s.prices[0]=25;
            equipmentBook.Observe(s);
            Must(JointValue(s,head,13,23,out detail)==0&&JointValue(s,head,23,26,out detail)>0,"price update");
            s.stock[0]="Tech|Speed|0|5|0|0.05";equipmentBook.Observe(s);
            s.hp=20;
            Must(StepUtility(s,"Health",0,10,0)>StepUtility(s,"Health",0,10,3),"health diminishing returns");
            s.objectCount=0;equipmentBook.Observe(s);
            Must(JointValue(s,head,24,27,out detail)>0,"prior visible menu retained");
            equipmentBook.Clear();
            Must(JointValue(s,head,24,27,out detail)==0,"no prior episode dependency");
            Console.WriteLine("PASS fragment projection checks="+n+" conditional step="+crossed.ToString("F4"));
        }
    }
}
