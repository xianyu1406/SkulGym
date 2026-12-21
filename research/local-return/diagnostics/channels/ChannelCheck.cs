// Offline dependency witnesses for the unchanged decision functions.
// These adapters provide numerical state and JSON only, with no game runtime.
using System;
using System.Linq;
using System.IO;
using System.Web.Script.Serialization;
using System.Collections.Generic;
using System.Globalization;
namespace UnityEngine {
    static class JsonUtility {
        public static T FromJson<T>(string data){return new JavaScriptSerializer().Deserialize<T>(data);}
    }
}
namespace SkulGym {
    public sealed partial class State {
        public int frame,enemyCount,room;
        public bool blocked,dialogue,invulnerability,evasion,skill1Ready,skill2Ready;
        public string skill1,skill2,actionType,skull,nextSkull,essence;
        public float motionTime,shield,hp,maxHp,damage,taken,harm3,harm9,harm21,exposed9,expectedStrike;
    }
    static class Performance {
        public static float Share(string a,string b,float fallback){return fallback;}
    }
    internal static partial class Pilot {
        const int SkillA=128,SkillB=256;
        static float Magic(string key){return .5f;}
        static int Choice(State s,float a,float b,float c,float d){
            s.harm3=a;s.harm9=b;s.harm21=c;s.exposed9=d;
            return skills.Pick(s);
        }
        public class Pair {
            public string a,b;
            public int frame,episode;
            public float shield;
            public float[] old,fresh,alternate;
        }
        static object Compare(Pair pair,State s){
            s.skill1=pair.a;s.skill2=pair.b;s.shield=pair.shield;
            float[] x=pair.old,n=pair.fresh,m=pair.alternate;
            int u=Choice(s,x[0],x[1],x[2],x[3]);
            int f=Choice(s,n[0],n[1],n[2],n[3]);
            int one=Choice(s,x[0],x[1],n[2],x[3]);
            int two=Choice(s,x[0],x[1],x[2],n[3]);
            int o=Choice(s,m[0],m[1],m[2],m[3]);
            if(Choice(s,n[0],n[1],x[2],x[3])!=u)throw new Exception("unexpected dependency");
            return new{episode=pair.episode,frame=pair.frame,original=u,candidate=f,only21=one,onlyExposed9=two,alternative=o};
        }
        public static int Main(string[] args){
            var fmt=new JavaScriptSerializer(){MaxJsonLength=256*1024*1024};
            var bank=fmt.Deserialize<SkillPrior>(File.ReadAllText(args[0]));
            skills.Load(Path.GetFullPath(args[0]));int n=0;
            var s=new State(){skill1Ready=true,skill2Ready=true,shield=0,hp=70,maxHp=100,skull="synthetic"};
            int[] totals=new int[4];var examples=new object[4];
            foreach(string a in bank.names)foreach(string b in bank.names){
                if(a==b)continue;
                n++;s.skill1=a;s.skill2=b;
                int original=Choice(s,0,0,0,0);
                for(int i=0;i<4;i++){
                    int pick=Choice(s,i==0?1:0,i==1?1:0,i==2?1:0,i==3?1:0);
                    if(pick==original)continue;
                    totals[i]++;
                    if(examples[i]==null)examples[i]=new{a=a,b=b,original=original,changed=pick};
                }
            }
            if(totals[0]!=0||totals[1]!=0||totals[2]<1||totals[3]<1)throw new Exception("channel control");
            bool[] before=new bool[2];float[] value=new float[2];
            s.essence="effect";pressure=0;Exchange.Clear();
            Exchange.Record(s.essence,"Double damage dealt and damage taken");
            for(int j=0;j<2;j++){
                s.harm3=s.harm9=s.harm21=0;s.exposed9=j;
                before[j]=CommitEssence(s);value[j]=s.exchangeValue;
            }
            if(!before[0]||before[1])throw new Exception("synthetic essence witness");
            var list=fmt.Deserialize<List<Pair>>(File.ReadAllText(args[1]));
            var observed=new List<object>();
            foreach(Pair p in list)observed.Add(Compare(p,s));
            var proof=new{names=bank.names.Length,ordered_pairs=n,changed=totals,examples=examples,accept=before,scores=value,held=observed};
            File.WriteAllText(args[2],fmt.Serialize(proof));
            Console.WriteLine("PASS skill priority and active essence dependency controls "+n+" synthetic combinations "+list.Count+" snapshots");
            return 0;
        }
    }
}
