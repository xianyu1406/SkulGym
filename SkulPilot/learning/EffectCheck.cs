using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;
namespace SkulGym {
    internal static partial class Pilot {
        static void Verify(string s,double target){
            float actual=Consequences.SustainedFraction(s);
            if(Math.Abs(actual-target)>.0001)throw new Exception(s+" expected "+target+" observed "+actual);
        }
        public static void CheckEffects(string[] args){
            Verify("当生命达到 <color=#234555>50%</color> 以上，生命会持续减少。",.50);
            Verify("自身HP在65％以上时每秒减少2点。",.65);
            Verify("Health drains if it rises above 35%.",.35);
            Verify("HP slowly drains at 70% or above.",.70);
            Verify("体力为45%以上时攻击力增加12%。",1);
            Verify("敌人的体力在50%以上时会不断减少。",1);
            Verify("持续减少技能冷却时间",1);
            Verify("When above 50% HP, critical chance increases.",1);
            Verify("生命上限增加40，受击时回复3%。",1);
            Environment.SetEnvironmentVariable("PILOT_POOL",args[0]);
            LoadPool();Evidence.Start(args[1]);
            var s=new State{unlocked=new string[0],inscriptions=File.ReadAllLines(args[2]),darkQuartz=10000};
            SnapshotStats(s);
            var js=new JavaScriptSerializer();
            foreach(string line in File.ReadLines(args[3])){
                string[] c=line.Split('\t');
                int price=int.Parse(c[0]);string[] tokens=c[1].Split('|');
                int mode=int.Parse(c[2]);
                Consequences.Clear();decisions.Clear();
                if(mode!=0)Consequences.Register(tokens[1],mode==3?"超过50%体力时持续降低生命值":"",mode==3?0:mode);
                Bid q=new Bid{offer=c[1],price=price};
                bool allowed=AllowUnlock(s,tokens,q);
                var team=new State{maxHp=330,difficulty=10,chapter="Chapter5",skull="Unknown",nextSkull="Partner",slots=new string[9],items=new string[0],hasEssence=true};
                int slot;var kit=new Kit(team,false);
                float gain=kit.Gain(new Piece(tokens,1,kit.m,team),out slot);
                Console.WriteLine(js.Serialize(new{name=tokens[1],quote=c[1],mode=mode,delta=gain,allowed=allowed,estimate=q.extra,reason=q.reason}));
            }
        }
    }
    public class CostCheck {public static void Main(string[] args){Pilot.CheckEffects(args);}}
}
