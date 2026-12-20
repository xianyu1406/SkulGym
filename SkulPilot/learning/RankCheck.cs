using System;
using System.IO;
using System.Web.Script.Serialization;
namespace UnityEngine {
    internal static class JsonUtility {
        public static T FromJson<T>(string data){return new JavaScriptSerializer().Deserialize<T>(data);}
    }
}
namespace SkulGym {
    public static class Check {
        static int n;
        static void Equal(float a,float b){if(Math.Abs(a-b)>.0001f || Single.IsNaN(a)||Single.IsNaN(b))throw new Exception("mismatch "+a+" vs "+b);}
        public static void Main(string[] args){
            try{Run(args);}catch(Exception e){Console.WriteLine(e.GetType().Name+" "+e.Message+" "+e.StackTrace);Environment.ExitCode=1;}
        }
        static void Run(string[] args){
            FutureRanks.Load(args[0]);
            int states=0;
            for(int a=0;a<4;a++)for(int b=0;b<4;b++){
                float prior=0;
                for(int money=0;money<=281;money++){
                    float actual=FutureRanks.Opportunity(a,b,money);
                    if(actual<prior-.0001)throw new Exception("budget monotonicity");
                    Equal(actual,FutureRanks.Opportunity(b,a,money));
                    if(money==0)Equal(actual,0);
                    if(money>=280)Equal(actual,FutureRanks.Merit(3,3)-FutureRanks.Merit(a,b));
                    prior=actual;n++;
                }
                for(int r=0;r<4;r++)foreach(bool magnet in new[]{false,true})for(int chapter=1;chapter<=5;chapter++)
                for(int side=0;side<2;side++)foreach(int path in new[]{1,5})foreach(bool free in new[]{true,false})
                foreach(int money in new[]{0,1,9,10,14,29,30,39,40,44,70,99,100,120,130,170,215,280}){
                    var f=FutureRanks.Project(magnet,chapter,side,path,money,a,b,r,free);
                    var mirror=FutureRanks.Project(magnet,chapter,side,path,money,b,a,r,free);
                    Equal(f.hold,mirror.hold);Equal(f.replaceActive,mirror.replacePartner);
                    Equal(f.replacePartner,mirror.replaceActive);
                    if(free&&a==r)Equal(f.hold,f.replaceActive);
                    if(free&&b==r)Equal(f.hold,f.replacePartner);
                    if(chapter==5)Equal(f.hold+f.replaceActive+f.replacePartner,0);
                    if(money>=280){
                        var more=FutureRanks.Project(magnet,chapter,side,path,money+150,a,b,r,free);
                        Equal(f.hold,more.hold);Equal(f.replaceActive,more.replaceActive);Equal(f.replacePartner,more.replacePartner);
                        if(a==3&&b==3)Equal(f.hold,0);
                    }
                    if(chapter<5&&f.support<=0)throw new Exception("no support");
                    states++;
                }
            }
            Console.WriteLine("rank states="+n+" forecasts="+states+" symmetry, monotonicity and end checks passed");
        }
    }
}
