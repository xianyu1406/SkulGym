using System;
using System.IO;
using System.Collections.Generic;
namespace SkulGym {
    public sealed partial class State{
        public string skull,nextSkull,essence;
        public int frame,room,enemyCount;
        public float taken,maxHp,hp,exposed9,expectedStrike,shield;
        public bool blocked,dialogue;
    }
    internal static class Performance{
        internal static float Share(string a,string b,float prior){return prior;}
    }
    internal static partial class Pilot{
        static float Magic(string s){return .5f;}
    }
    public class TradeCheck {
        static void Test(string text,int school,bool risk){
            Exchange.Effect e=Exchange.Parse(text);
            if(e.attribute!=school||(e.exposure>0)!=risk)throw new Exception("parse "+text);
        }
        static void Main(string[] args){
            Test("Physical damage dealt and damage received are doubled for 7 seconds.",-1,true);
            Test("魔法伤害和承受的伤害变为2倍，对敌人造成额外打击。",1,true);
            Test("对敌人造成的物理伤害和受到的伤害都会增加到2倍",-1,true);
            Test("造成物理伤害。敌人受到的伤害加深2倍",-1,false);
            Test("造成物理伤害，自身受击伤害降低50%",-1,false);
            Test("deal physical damage. Enemies take double damage",-1,false);
            Test("deal magic damage. Take reduced incoming damage.",1,false);
            Test("deal doubled physical damage.",-1,false);
            Test("",0,false);
            Exchange.Record("A","physical damage dealt and damage taken double");
            Exchange.Record("B","magic damage dealt and damage taken double");
            Exchange.Effect a,b;
            if(!Exchange.Get("A",out a)||!Exchange.Get("B",out b))throw new Exception("store");
            int samples=0;int choices=0;
            for(int life=1;life<=10;life++)for(int shield=0;shield<=3;shield++)
            for(int rate=0;rate<=10;rate++){
                float old=100;
                for(int i=0;i<=50;i++){
                    float x=Exchange.Value(a,i*.02f,life*.1f,shield*.1f,rate*.1f);
                    float y=Exchange.Value(b,1-i*.02f,life*.1f,shield*.1f,rate*.1f);
                    if(float.IsNaN(x)||Math.Abs(x-y)>.00001||x>=old)throw new Exception("symmetry or monotonicity");
                    old=x;samples++;if(x>.025)choices++;
                }
            }
            if(choices==0||choices==samples)throw new Exception("constant policy");
            Console.WriteLine("grid="+samples+" allow="+choices+" withheld="+(samples-choices));
            foreach(string file in args)foreach(string row in File.ReadLines(file)){
                string[] t=row.Split('\t');Exchange.Effect e=Exchange.Parse(t[2]);
                if(e.exposure<=0)continue;
                Console.WriteLine(t[0]+" school="+e.attribute+" physical="+Exchange.Value(e,.05f,.98f,.05f,.6f)+" magic="+Exchange.Value(e,.95f,.98f,.05f,.6f));
            }
        }
    }
}
