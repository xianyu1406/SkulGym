using System;
using System.IO;
using System.Collections.Generic;
using UnityEngine;
namespace SkulGym {
    public sealed partial class State {
        public float optionA,optionB;
        public int skillWindows,skillChoices,priorityChanges;
    }
#pragma warning disable 0649
    [Serializable] internal class SkillPrior {public string[] names;public float[] values;}
#pragma warning restore 0649
    internal static partial class Pilot {
        // Short-term returns compare only the two skills on the current head.
        // Successful actions are confirmed by the next animation. Unseen skills
        // retain their normal priority until there is sufficient evidence.
        sealed class SkillChoice {
            sealed class Arm {
                public float average,cover;
                public int count;
            }
            readonly Dictionary<string,float[]> bank=new Dictionary<string,float[]>();
            readonly Dictionary<string,Arm> recent=new Dictionary<string,Arm>();
            int room,start;
            string candidate,head;
            bool seen;
            float damage,hp,taken;
            int protection;
            public int windows,chosen,changed;
            public void Load(string file){
                bank.Clear();recent.Clear();room=-1;candidate="";windows=chosen=changed=0;
                if(String.IsNullOrEmpty(file))return;
                string path=Path.Combine(Path.GetDirectoryName(file),"skills.json");
                if(!File.Exists(path))return;
                var p=JsonUtility.FromJson<SkillPrior>(File.ReadAllText(path));
                if(p==null||p.names.Length*5!=p.values.Length)throw new InvalidDataException("Skill prior");
                for(int i=0;i<p.names.Length;i++){
                    var row=new float[5];Array.Copy(p.values,i*5,row,0,5);
                    bank.Add(p.names[i],row);
                }
            }
            public float Lag(string key,float fallback){
                float[] q;
                if(String.IsNullOrEmpty(key)||!bank.TryGetValue(key,out q))return fallback;
                return fallback+(q[3]-fallback)*q[4];
            }
            static string Key(State s,string skill){return s.skull+"|"+skill;}
            public void Watch(State s){
                if(String.IsNullOrEmpty(candidate))return;
                int age=s.frame-start;
                if(age<0||age>50||s.room!=room||s.blocked||s.dialogue||s.skull!=head||s.hp<=0){candidate="";return;}
                if(age>=1&&age<=7&&s.actionType=="Skill")seen=true;
                if(age>8&&!seen){candidate="";return;}
                if(age<=15&&(s.invulnerability||s.evasion))protection++;
                if(age<48)return;
                float cap=Math.Max(s.maxHp,1);
                float net=Math.Min(.15f,Math.Max(-.25f,(s.hp-hp)/cap));
                float hurt=Math.Min(.42f,Math.Max(0,s.taken-taken)/cap);
                float returned=(float)Math.Log(1+Math.Max(0,s.damage-damage)/50)-2.4f*hurt+1.5f*net;
                Arm a;
                if(!recent.TryGetValue(candidate,out a))recent[candidate]=a=new Arm();
                float rate=1f/Math.Min(26,++a.count);
                a.average+=rate*(returned-a.average);a.cover+=rate*(protection/15f-a.cover);
                candidate="";windows++;
            }
            public void Record(State s,int keys){
                if(!String.IsNullOrEmpty(candidate)||s.blocked||s.dialogue||s.enemyCount==0||s.hp<=0)return;
                string skill=(keys&SkillA)!=0?s.skill1:(keys&SkillB)!=0?s.skill2:null;
                if(String.IsNullOrEmpty(skill)||s.actionType=="Skill"&&s.motionTime<.6f)return;
                candidate=Key(s,skill);head=s.skull;seen=false;room=s.room;start=s.frame;protection=0;
                damage=s.damage;hp=s.hp;taken=s.taken;
            }
            float Value(State s,string skill,out int count,out float measured){
                Arm a;float[] row;
                float cover=0,prior=0;
                if(bank.TryGetValue(skill,out row)){prior=row[0];cover=row[1]*row[4];}
                count=0;measured=0;
                if(recent.TryGetValue(Key(s,skill),out a)){
                    count=a.count;measured=a.average;
                    cover+=(a.cover-cover)*count/(count+8);
                }
                float cost=Math.Min(1,Lag(skill,40)/42f);
                ThreatTrace.Skill(s);
                float risk=Math.Min(1,s.harm21+s.exposed9*.45f)*(1-.6f*Math.Min(1,s.shield/15));
                return prior-risk*(cost-1.35f*cover);
            }
            public int Pick(State s){
                if(!s.skill1Ready)return s.skill2Ready?SkillB:0;
                if(!s.skill2Ready||String.IsNullOrEmpty(s.skill1)||String.IsNullOrEmpty(s.skill2))return SkillA;
                float a,b;int n,m;
                float p=Value(s,s.skill1,out n,out a),q=Value(s,s.skill2,out m,out b);
                float visits=Math.Min(n,m),local=visits/(visits+14);
                s.optionA=(1-local)*p+local*Math.Min(1,Math.Max(-1,a-b))*.5f;
                s.optionB=(1-local)*q+local*Math.Min(1,Math.Max(-1,b-a))*.5f;
                chosen++;
                if(s.optionB>s.optionA+.045f){changed++;return SkillB;}
                return SkillA;
            }
        }
        static readonly SkillChoice skills=new SkillChoice();
    }
}
