using System;
using System.IO;
using UnityEngine;

namespace SkulGym {
    public sealed partial class State {
        public float harm3,harm9,harm21,exposed9,legacyRisk;
        public int sequencePredictions;
    }
    internal static partial class Pilot {
        // The same timestamped features used at training time. Observations are
        // read before the new button chord, and no frame from the future is used.
        sealed class Timeline {
            ForecastNet net;
            readonly int[] tracked={6,7,8,11,14,15,16,27,32,34};
            readonly float[][] history=new float[12][];
            readonly int[] times=new int[12];
            readonly float[] baseRow=new float[32],extra=new float[8],input=new float[64],output=new float[4];
            int room=-1;bool active;
            public int count;
            public void Start(string path){
                net=null;room=-1;active=false;count=0;
                if(String.IsNullOrEmpty(path))return;
                string file=Path.Combine(Path.GetDirectoryName(path),"forecast.json");
                if(!File.Exists(file))return;
                net=JsonUtility.FromJson<ForecastNet>(File.ReadAllText(file));
                if(net==null||!net.Ready())throw new InvalidDataException("Time model");
                for(int i=0;i<12;i++){history[i]=new float[40];times[i]=-100;}
            }
            public void Observe(State s){
                active=false;
                if(net==null)return;
                if(s.room!=room||s.frame==0){
                    room=s.room;for(int i=0;i<12;i++)times[i]=-100;
                }
                if(s.blocked||s.dialogue||s.hp<=0||s.enemies==null||s.enemyCount<=0||s.projectiles==null||s.enemyMotionClips==null)return;
                int q=s.frame%12;
                Risk.Features(s,baseRow);Residual.Cues(s,extra);
                Array.Copy(baseRow,history[q],32);Array.Copy(extra,0,history[q],32,8);
                times[q]=s.frame;active=true;
            }
            void Deltas(int start,int stamp,int age,float[] row){
                int earlier=(stamp-age+12)%12;
                bool seen=times[earlier]==stamp-age;
                for(int j=0;j<tracked.Length;j++){
                    int key=tracked[j];
                    input[start+j]=seen?row[key]-history[earlier][key]:0;
                }
            }
            public float Predict(State s,float[] features,float x,float y,float legacy){
                if(!active||net==null)return legacy;
                var current=history[s.frame%12];
                Array.Copy(features,input,32);
                if(x==0&&y==0)Array.Copy(current,32,input,32,8);
                else{
                    Residual.Cues(s,extra,x,y);
                    Array.Copy(extra,0,input,32,8);
                }
                input[40]=s.halfWidth;input[41]=s.bodyHeight;
                input[42]=Math.Min(1,s.shield/20);input[43]=Math.Max(0,Math.Min(10,s.difficulty))/10f;
                // Side hypotheses change the present geometry, never invent a
                // past velocity from an instantaneous hypothetical displacement.
                Deltas(44,s.frame,3,current);Deltas(54,s.frame,9,current);
                net.Forward(input,output);
                if(x==0&&y==0){
                    s.harm3=output[0];s.harm9=output[1];s.harm21=output[2];s.exposed9=output[3];s.legacyRisk=legacy;count++;
                }
                return .20f*legacy+.80f*output[1];
            }
        }
        static readonly Timeline timeline=new Timeline();
    }
}
