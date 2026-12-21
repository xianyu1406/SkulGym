using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace SkulGym {
#pragma warning disable 0649
    [Serializable] internal sealed class LoadoutRegression {
        public int version;
        public string[] keys;
        public float[] outgoing,health;
    }
#pragma warning restore 0649
    internal static partial class Pilot {
        // Predictive regularized residuals, calibrated from earlier runs only.
        // Missing terms contribute zero. Neither coefficient denotes causal lift.
        internal static class Evidence {
            static readonly Dictionary<string,float> table=new Dictionary<string,float>();
            static float[,] together=new float[37,37];
            static float[] regular=new float[37];
            internal static bool active;
            internal static void Start(string file){
                table.Clear();active=false;
                Array.Clear(together,0,together.Length);Array.Clear(regular,0,regular.Length);
                if(String.IsNullOrEmpty(file))return;
                var m=JsonUtility.FromJson<LoadoutRegression>(File.ReadAllText(file));
                if(m==null||m.version!=1||m.keys==null||m.keys.Length!=m.outgoing.Length||m.keys.Length!=m.health.Length)
                    throw new InvalidDataException("Invalid loadout regression");
                for(int i=0;i<m.keys.Length;i++){
                    float w=m.outgoing[i]*72f+m.health[i]*52f;
                    if(float.IsInfinity(w)||float.IsNaN(w))throw new InvalidDataException("Invalid loadout weight");
                    table.Add(m.keys[i],Math.Max(-9,Math.Min(9,w)));
                }
                active=true;
                for(int j=1;j<names.Length;j++){
                    regular[j]=Weight("effect/"+names[j]);
                    for(int k=1;k<j;k++)together[j,k]=.42f*Weight("pair/"+Ordered(names[j],names[k]));
                }
            }
            static string Ordered(string a,string b){return String.CompareOrdinal(a,b)<0?a+"+"+b:b+"+"+a;}
            internal static string Family(string name){
                if(String.IsNullOrEmpty(name))return "";
                int n=name.Length;
                if(n>=3&&name[n-2]=='_' && name[n-1]>='2' && name[n-1]<='5')name=name.Substring(0,n-2);
                return name.ToLowerInvariant();
            }
            static float Weight(string k){
                float v;return table.TryGetValue(k,out v)?v:0;
            }
            static float Member(string family,int tier){
                if(family=="")return 0;
                return Weight("skull/"+family)+Weight("grade")*tier*.45f+(tier>=2?Weight("rare/"+family):0);
            }
            internal static float Partners(string a,string ar,string b,string br){
                if(!active)return 0;
                string x=Family(a),y=Family(b);
                return Member(x,Grade(ar))+Member(y,Grade(br))+(x!=""&&y!=""?Weight("team/"+Ordered(x,y)):0);
            }
            internal static float Companion(string name){return !active||String.IsNullOrEmpty(name)?0:Weight("essence/"+name)+Weight("charged");}
            internal static float Power(string name,int level){return !active||level<1?0:Weight("ability/"+name)*(float)Math.Sqrt(level);}
            internal static float Gear(string name,int rank){return active?Weight("item/"+name)+.32f*rank*Weight("quality"):0;}
            internal static float[] Affinities(State s){
                var w=new float[37];if(!active)return w;
                string x=Family(s.skull),y=Family(s.nextSkull);
                for(int k=1;k<names.Length;k++){
                    float c=(x!=""?Weight("affinity/"+x+"+"+names[k]):0)+(y!=""?Weight("affinity/"+y+"+"+names[k]):0);
                    w[k]=.42f*Weight("active")+.58f*c;
                }
                return w;
            }
            internal static float Score(Kit kit){
                if(!active)return 0;
                float v=0;
                foreach(var piece in kit.pieces)if(piece!=null)v+=piece.evidence;
                for(int k=1;k<names.Length;k++){
                    int count=kit.count[k];
                    if(count<=0)continue;
                    int step=StepFor(k,count);
                    if(step==0)continue;
                    v+=regular[k]*step+kit.affinity[k];
                    for(int h=1;h<k;h++)if(kit.count[h]>0 && StepFor(h,kit.count[h])>0)v+=together[k,h];
                }
                return v;
            }
        }
        internal static int StepFor(int index,int amount){
            var map=levels[index];
            if(map==null)return amount>=4?2:amount>=2?1:0;
            int n=0;for(int j=1;j<map.Length;j++)if(amount>=map[j])n=j;
            return n;
        }
    }
}
