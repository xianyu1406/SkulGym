// Exercise the compiled planner, including budget and refusal paths, without starting Skul.
using System;
using System.IO;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using System.Linq;
namespace UnityEngine {
    internal static class JsonUtility {
        public static string ToJson(object x){return new JavaScriptSerializer().Serialize(x);}
        public static T FromJson<T>(string json){return new JavaScriptSerializer().Deserialize<T>(json);}
    }
}
namespace SkulGym {
    // These older snapshots have neither live combat channel counts nor a
    // stat container. Match the game's missing-observation path (no delta).
    internal static class BuildValue {
        internal class Context {internal float Delta(Pilot.Piece[] p){throw new InvalidOperationException("No live context in archive");}}
    }
    internal static class ItemStats {
        public static float Value(State s,string name,float share){return 0;}
        public static BuildValue.Context Context(State s,Pilot.Piece[] p,float share){return null;}
    }
    internal static class Performance {
        public static float Value(string name){return 0;}
        public static float Share(string a,string b,float prior){return prior;}
    }
    internal class State {
        public int[] traits;public string[] tech;public int clearedLevel;
        public string skull="",nextSkull="",rank="",otherRank="",category="",chapter="",skill1="",skill2="",otherSkills="",essence="",map="";
        public string[] inscriptions,slots,items,unlocked,upgrades;
        public int difficulty,room,frame,gold,bones,darkQuartz,revives,quartz,stage,awakenCost,otherCost;
        public bool hasEssence;
        public float hp,maxHp,shield;public int wins;
    }
    internal static partial class Pilot {
        static int t=0;
        static string folder="";
        static bool Has(string s,string part){return !String.IsNullOrEmpty(s)&&s.IndexOf(part,StringComparison.OrdinalIgnoreCase)>=0;}
        static int Chapter(State s){return int.Parse(s.chapter.Substring(s.chapter.Length-1));}
        static int Price(string n,string r){
            if(String.IsNullOrEmpty(n)||n=="skul"||n=="Skul")return 0;
            return new[]{10,30,100,0}[Grade(r)];
        }
        static void Reverse(State r){
            var a=r.skull;r.skull=r.nextSkull;r.nextSkull=a;
            var q=r.rank;r.rank=r.otherRank;r.otherRank=q;
            int u=r.awakenCost;r.awakenCost=r.otherCost;r.otherCost=u;
        }
        static void CheckFragments(State r){
            r.awakenCost=Price(r.skull,r.rank);r.otherCost=Price(r.nextSkull,r.otherRank);
            var left=new Evolutions(r);
            Reverse(r);var right=new Evolutions(r);Reverse(r);
            float prev=-.01f;
            for(int b=0;b<=280;b++){
                var p=left.Solve(b);var q=right.Solve(b);
                int early=left.Reserve(b,false),late=left.Reserve(b,true);
                if(early>b||early<late||late!=p.spent||early!=right.Reserve(b,false)||late!=right.Reserve(b,true))
                    throw new Exception("asymmetric fragment carry");
                if(r.awakenCost==0 && r.otherCost==0 && early!=0)throw new Exception("saving for a maxed pair");
                if(p.gain+.0005f<prev || p.spent>b || p.first<0 || p.second<0 || p.spent<0 || Math.Abs(p.gain-q.gain)>.0006f)throw new Exception("asymmetric route or unaffordable upgrade");
                if(p.spent>0){
                    int next=left.OtherFirst(p)?r.otherCost:r.awakenCost;
                    if(next<=0 || next>b)throw new Exception("invalid first payment");
                }
                if(b%29==0){
                    r.bones=b;string ev;
                    float x=left.Marginal(r,out ev);Reverse(r);float y=right.Marginal(r,out ev);Reverse(r);
                    if(Math.Abs(x-y)>.0006f || x<0)throw new Exception("asymmetric expected gain");
                }
                prev=p.gain;
            }
        }
        public static void Main(string[] args){
            Environment.SetEnvironmentVariable("PILOT_POOL",args[0]);
            LoadPool();
            Evidence.Start(args.Length>3?args[3]:"");
            if(args.Length>4){
                outlook.Load(args[4]);
                if(args.Length>5){Environment.SetEnvironmentVariable("PILOT_PROGRESS",args[5]);LoadRewards();}
                var js=new JavaScriptSerializer();
                foreach(string line in File.ReadLines(args[2])){
                    var r=js.Deserialize<State>(line);SnapshotStats(r);
                    var k=new Kit(r);
                    float value=Evidence.Score(k)+Evidence.Partners(r.skull,r.rank,r.nextSkull,r.otherRank)+Evidence.Companion(r.essence);
                    foreach(var p in r.upgrades??new string[0]){
                        var z=p.Split('/');value+=Evidence.Power(z[0],int.Parse(z[1]));
                    }
                    var rich=new Bid{price=450,value=-100};outlook.Estimate(r,k,rich,"",9500);
                    var poor=new Bid{price=450,value=-100};outlook.Estimate(r,k,poor,"",360);
                    if(poor.value>0)throw new Exception("spent unavailable gold");
                    CheckFragments(r);
                    Console.WriteLine(js.Serialize(new{value=value,rich=rich.value,poor=poor.value,gain=rich.marginal}));
                }
                return;
            }
            var s=new State{darkQuartz=3000,unlocked=new string[0],inscriptions=File.ReadAllLines(args[1])};
            SnapshotStats(s);
            foreach(string line in File.ReadLines(args[2])){
                Bid bid=new Bid{offer=line,price=150};
                bool b=AllowUnlock(s,line.Split('|'),bid);
                string name=line.Split('|')[1];
                s.darkQuartz=160;
                if(AllowUnlock(s,line.Split('|'),new Bid{offer=line,price=150}))throw new Exception("reserve");
                s.darkQuartz=3000;
                blockedUnlocks.Add(name);
                if(AllowUnlock(s,line.Split('|'),new Bid{offer=line,price=150}))throw new Exception("exclusion");
                blockedUnlocks.Clear();
                Console.WriteLine(UnityEngine.JsonUtility.ToJson(new{name=name,allow=b,reason=bid.reason,evidence=bid.extra}));
            }
        }
    }
}
