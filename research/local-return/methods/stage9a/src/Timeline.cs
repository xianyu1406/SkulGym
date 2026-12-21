using System;
using System.IO;
using UnityEngine;

namespace SkulGym {
    public sealed partial class State {
        public float harm3,harm9,harm21,exposed9,legacyRisk;
        public int sequencePredictions,guardOpportunities,guardChoices,guardResponses;
    }
    internal static partial class Pilot {
        // The same timestamped features used at training time. Observations are
        // read before the new button chord, and no frame from the future is used.
        sealed partial class Timeline {
            ForecastNet net;
            readonly int[] tracked={6,7,8,11,14,15,16,27,32,34};
            readonly float[][] history=new float[12][];
            readonly int[] times=new int[12];
            readonly float[] baseRow=new float[32],extra=new float[8],input=new float[64],output=new float[4];
            int room=-1;bool active;
            public int count;
            Tactical timingCost;
            float[] input2=new float[71],out2=new float[5];
            static readonly int[] observedIndices={6,7,8,11,13,15,17,25,32,34};
            int protectionTests,protectionStarts,protectionReads,lastAttempt=-120;
            internal int Evaluated(){return protectionTests;}
            internal int Attempted(){return protectionStarts;}
            internal int Responded(){return protectionReads;}
            void LoadDodge(){
                timingCost=null;protectionReads=protectionStarts=protectionTests=0;lastAttempt=-120;
                if(!DecisionStudy.Do(2)||!Components.Clock)return;
                string file=Environment.GetEnvironmentVariable("PILOT_DODGE");
                if(String.IsNullOrEmpty(file))return;
                timingCost=JsonUtility.FromJson<Tactical>(File.ReadAllText(file));timingCost.Validate();
            }
            float ExpectedPositionCost(State s,int direction,float distance){
                bool blocked=direction==L?s.wallLeft:s.wallRight;
                float dx=blocked?0:(direction==R?distance:-distance);
                float value=.4f*Risk.Predict(s,dx*.52f,0)+Risk.Predict(s,dx,0);
                if(s.grounded){
                    Walk.Floor q=nav.Here(s.footX+dx,s.footY,.7f);
                    if(q==null)value+=.34f;
                    else if(q.harm||q.pad)value+=.42f;
                }
                if(blocked)value+=.08f;
                float nearest=30;
                for(int i=0;i<s.enemyCount;i++){
                    int k=i*13;if(s.enemies[k+4]<=0||s.enemies[k+7]>4)continue;
                    float gap=Math.Abs(s.enemies[k]-dx)-s.enemies[k+8]*.5f-s.halfWidth;
                    nearest=Math.Min(nearest,Math.Max(0,gap)+Math.Abs(s.enemies[k+1])*.5f);
                }
                return value+.012f*Math.Min(10,nearest);
            }
            static float Unit2(float f){return Math.Max(0,Math.Min(1,f));}
            internal int Protect(State s,int key){
                if(timingCost==null||!active||s.hp<=0||s.maxHp<1||t<=1||s.blocked||s.dialogue||End)return key;
                if(t-lastAttempt>0&&t-lastAttempt<7&&(s.evasion||s.invulnerability)){
                    protectionReads++;lastAttempt=-120;
                }
                if((key&(Use|OK|Cancel|Dash|Down))!=0 || s.invulnerability||s.evasion||!s.dashReady||
                   (priorKey&Dash)!=0 || t-lastDodge<12 || s.frame-idle>=610)return key;
                var current=history[s.frame%12];var v=input2;
                Array.Copy(current,0,v,0,36);Array.Copy(current,37,v,36,3);
                v[39]=Unit2(s.shield/24);v[40]=Unit2(s.maxHp/400);v[41]=Unit2(s.bodyHeight/2.3f);
                v[42]=Unit2(s.halfWidth/.66f);v[43]=Unit2(s.difficulty/10f);v[44]=Unit2(s.recoverable/s.maxHp);
                v[45]=(key&3)!=0?1:0;v[46]=(key&Jump)!=0?1:0;v[47]=(key&Attack)!=0?1:0;
                v[48]=(key&(SkillA|SkillB))!=0?1:0;v[49]=(key&Swap)!=0?1:0;v[50]=(key&Ess)!=0?1:0;
                int at=51;
                for(int n=0;n<2;n++){
                    int age=n==0?3:9;
                    int earlier=(s.frame-age+12)%12;
                    bool seen=times[earlier]==s.frame-age;
                    foreach(int k in observedIndices)v[at++]=seen?current[k]-history[earlier][k]:0;
                }
                long guardStart=DecisionStudy.Enter();Components.forecasts++;timingCost.Estimate(v,out2);DecisionStudy.Exit(2,guardStart);protectionTests++;
                float now=timingCost.Exposure(out2);
                float reserve=timingCost.prices[timingCost.Group(v)];
                // A detour is expensive while crossing a gap. Value an available
                // reassembly and the active character's actual margin separately.
                float slack=Unit2((s.hp+s.shield)/s.maxHp);
                float replace=SpareLife(s);
                float limit=.37f+.61f*slack+.68f*replace+reserve;
                if((key&(SkillA|SkillB|Swap|Ess))!=0)limit+=.74f;
                if(!s.grounded||nav.InFlight(s)||nav.Crossing(s))limit+=1.45f;
                if(s.retaliationTime>0)limit+=Math.Min(2,s.retaliationDamage*.09f);
                DecisionStudy.Protection(now,limit,out2);
                if(!(now>limit))return key;
                float reach=steering.Reach(s);
                float left=ExpectedPositionCost(s,L,reach),right=ExpectedPositionCost(s,R,reach);
                int face=s.facing>0?R:L;
                int side=Math.Abs(right-left)<.025f?face:left<right?L:R;
                if(Math.Min(left,right)>.33f&&now<limit+2.10f)return key;
                int lead=out2[0]>.55f*out2[1]?2:5;
                if(lead<3)side=face;
                if(!DecisionStudy.Guard(s,key,side|Dash,now,side==L?left:right))return key;
                s.dodgeLead=lead;
                s.policyAction=Why="protect exposed action";
                lastDodge=t;lastAttempt=t;protectionStarts++;
                return side|Dash;
            }


            public void Start(string path){LoadDodge();OpenClock(path);
                net=null;room=-1;active=false;count=0;
                if(String.IsNullOrEmpty(path))return;
                string file=Path.Combine(Path.GetDirectoryName(path),DecisionStudy.weight?"forecast_new.json":"forecast.json");
                if(!File.Exists(file))throw new InvalidDataException("Missing forecast weights");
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
                if(!active||net==null||!DecisionStudy.Do(1))return legacy;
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
                long start=DecisionStudy.Enter();Components.forecasts++;net.Forward(input,output);DecisionStudy.Exit(1,start);
                if(x==0&&y==0){
                    DecisionStudy.Forecast(output);s.harm3=output[0];s.harm9=output[1];s.harm21=output[2];s.exposed9=output[3];s.legacyRisk=legacy;count++;
                }
                return .20f*legacy+.80f*output[1];
            }
        }
        static readonly Timeline timeline=new Timeline();
    }
}
