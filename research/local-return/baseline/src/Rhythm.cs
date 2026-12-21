using System;
using System.IO;
using System.Collections.Generic;
using UnityEngine;

namespace SkulGym {
    public sealed partial class State {
        public float rhythmRisk,rhythmLead;
        public int rhythmActor,rhythmDodges;
    }
    // Cross-encounter impact statistics use both clocks. Unnamed poses retain the
    // last visible motion as context, even while a hurtbox temporarily disappears.
    internal sealed class Rhythm {
        struct Previous {public string clip;public int stamp;}
        readonly Dictionary<int,Previous> previous=new Dictionary<int,Previous>();
        readonly Dictionary<string,float[]> lookup=new Dictionary<string,float[]>();
        int room=-1;
        internal int dodges;
        public void Load(string basePath){
            lookup.Clear();previous.Clear();room=-1;dodges=0;
            if(String.IsNullOrEmpty(basePath))return;
            string path=Path.Combine(Path.GetDirectoryName(basePath),"rhythm.json");
            if(!File.Exists(path))return;
            var file=JsonUtility.FromJson<SweepLibrary>(File.ReadAllText(path));
            if(file==null||file.keys==null||file.values==null||file.keys.Length*10!=file.values.Length)throw new InvalidDataException("Rhythm model");
            for(int j=0;j<file.keys.Length;j++){
                float[] a=new float[10];
                Array.Copy(file.values,j*10,a,0,10);
                lookup.Add(file.keys[j],a);
            }
        }
        void Check(State s,string key,int id,float dx,float dy){
            float[] q;
            if(!lookup.TryGetValue(key,out q)||dx<q[0]-1.35f||dx>q[2]+1.35f||dy<q[1]-1.2f||dy>q[3]+1.2f)return;
            float rate=q[5]*(.55f+.45f*Math.Min(q[6]/22,1.5f));
            if(rate<s.rhythmRisk)return;
            s.rhythmRisk=rate;s.rhythmLead=q[4];s.rhythmActor=id;
        }
        public void See(State s){
            if(lookup.Count==0 || s.enemyTiming==null)return;
            if(s.room!=room){room=s.room;previous.Clear();}
            for(int j=0;j<s.enemyCount;j++){
                int k=j*13,u=j*3,id=s.enemyIds[j];
                if(s.enemies[k+7]!=2&&s.enemies[k+7]!=3||s.enemies[k+4]<=0)continue;
                string name=s.enemyMotionClips[j];
                float elapsed=s.enemyTiming[u],duration=s.enemyTiming[u+1],pace=s.enemyTiming[u+2];
                if(!String.IsNullOrEmpty(name)){
                    previous[id]=new Previous{stamp=s.frame,clip=name};
                    if(duration<=0)continue;
                }else{
                    Previous earlier;
                    if(!previous.TryGetValue(id,out earlier)||s.frame-earlier.stamp>=231)continue;
                    name="~"+earlier.clip;
                    if(duration<=0){elapsed=(s.frame-earlier.stamp)/60f;pace=1f/60;}
                }
                if(s.invulnerability||s.evasion||s.enemies[k+11]!=0||elapsed>=6.5f||elapsed<0||pace<=0)continue;
                string prefix=(s.enemyBodies[j]??"").Replace("(Clone)","")+"|"+name+"|";
                float dx=(s.footX-s.x-s.enemies[k])*(s.enemies[k+6]>=0?1:-1),dy=s.footY-s.y-s.enemies[k+1];
                int e=(int)Math.Floor(elapsed*20+.001f),r=(int)Math.Floor((duration-elapsed)*20+.001f);
                Check(s,prefix+"E"+e,id,dx,dy);
                if(r>=0&&r<64)Check(s,prefix+"R"+r,id,dx,dy);
            }
            if(s.rhythmRisk>.28f&&s.dashReady&&(s.forecastDelay==0||s.forecastDelay>s.rhythmLead)){
                s.forecastDelay=(int)Math.Round(s.rhythmLead);s.windowConfidence=Math.Min(.9f,.5f+s.rhythmRisk*.5f);s.threatFrom=s.rhythmActor;
            }
        }
    }
    internal static partial class Pilot {
        static readonly Rhythm rhythm=new Rhythm();
        static int FromHistory(State s){
            if(!s.dashReady || t-lastDodge<9 || s.invulnerability || s.evasion || s.rhythmActor==0 || s.rhythmRisk<.23f || s.rhythmLead>9.5f)return -1;
            int j=Array.IndexOf(s.enemyIds,s.rhythmActor);
            if(j<0)return -1;
            if(s.shield>12 && s.rhythmRisk<.37f && s.enemies[13*j+12]==0)return -1;
            int dir=EX(s,j)>s.footX?R:L;
            if(s.wallLeft)dir=R;
            if(s.wallRight)dir=L;
            s.policyAction=Why="evade learned rhythm";rhythm.dodges++;lastDodge=t;
            return dir|Dash;
        }
    }
}
