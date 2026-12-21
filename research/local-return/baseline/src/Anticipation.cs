using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace SkulGym {
    public sealed partial class State {
        public float expectedStrike,impactOffset;public int forecastActor,anticipationActions;
    }
#pragma warning disable 0649
    [Serializable] internal class SweepLibrary {
        public string[] keys;public float[] values;
    }
#pragma warning restore 0649
    // Replay prior motion observations in the attacker's current coordinate frame.
    // Every new observation also updates a run-local model of repeated patterns.
    internal class Anticipation {
        struct Mark {
            public int stamp;
            public string key;
            public float x,y,facing;
        }
        sealed class Learned {
            public int observed,hit;
            public float l,b,r,t;
            public void Sample(bool seen,float x1,float y1,float x2,float y2){
                observed++;
                if(!seen)return;
                float a=1f/Math.Min(25,++hit);
                l+=(x1-l)*a;b+=(y1-b)*a;r+=(x2-r)*a;t+=(y2-t)*a;
            }
        }
        readonly Dictionary<string,float[]> bank=new Dictionary<string,float[]>();
        readonly Dictionary<string,Learned> history=new Dictionary<string,Learned>();
        readonly Dictionary<int,Mark[]> actors=new Dictionary<int,Mark[]>();
        int room=-1;
        bool active;
        public int actions;
        public void Begin(string path){
            actors.Clear();bank.Clear();history.Clear();room=-1;actions=0;
            active=!String.IsNullOrEmpty(path);
            if(!active)return;
            var model=JsonUtility.FromJson<SweepLibrary>(File.ReadAllText(path));
            if(model==null || model.keys==null || model.values==null || model.values.Length!=model.keys.Length*9)
                throw new InvalidDataException("Malformed sweep model");
            for(int i=0;i<model.keys.Length;i++){
                var window=new float[9];Array.Copy(model.values,i*9,window,0,9);
                bank.Add(model.keys[i],window);
            }
        }
        public void See(State s){
            if(!active||s.enemyTiming==null || s.enemyBodies==null)return;
            if(s.room!=room){actors.Clear();room=s.room;}
            float best=.0f;
            for(int j=0;j<s.enemyCount;j++){
                int k=j*13,u=3*j;
                if(s.enemies[k+7]>4 || s.enemies[k+4]<=0 || (s.enemies[k+8]<.025f && s.enemies[k+7]!=2 && s.enemies[k+7]!=3) || s.enemies[k+11]!=0)continue;
                float x=s.x+s.enemies[k],y=s.y+s.enemies[k+1];
                if(Math.Abs(x-s.footX)>23||Math.Abs(y-s.footY)>15)continue;
                int id=s.enemyIds[j];
                Mark[] replay;
                if(!actors.TryGetValue(id,out replay))actors[id]=replay=new Mark[8];
                Mark past=replay[(s.frame+2)&7];
                if(past.key!=null&&s.frame-past.stamp==6){
                    float x1=0,y1=0,x2=0,y2=0;bool seen=false;
                    var w=s.sweeps;
                    if(w!=null)for(int a=0;a<w.Length;a+=5)if((int)w[a+4]==id){
                        x1=past.facing<0?past.x-w[a+2]:w[a]-past.x;
                        x2=past.facing<0?past.x-w[a]:w[a+2]-past.x;
                        y1=w[a+1]-past.y;y2=w[a+3]-past.y;
                        seen=true;break;
                    }
                    Learned prior;
                    if(!history.TryGetValue(past.key,out prior))history[past.key]=prior=new Learned();
                    prior.Sample(seen,x1,y1,x2,y2);
                }
                if(s.enemyTiming[u+1]<=0 || s.enemyTiming[u+2]<=.00001f || s.enemyTiming[u]>=5)continue;
                int length=(int)(s.enemyTiming[u+1]*20f+.5f),tick=(int)(s.enemyTiming[u]*20f+.001f);
                string code="|"+s.enemyMotionClips[j]+"|"+length+"|"+tick;
                string unit=(s.enemyBodies[j]??"").Replace("(Clone)","");
                string key=unit+code;
                float sign=s.enemies[k+6]<0?-1:1;
                replay[s.frame&7]=new Mark{stamp=s.frame,x=x,y=y,facing=sign,key=key};
                if(s.invulnerability||s.evasion)continue;
                if(s.dashReady && (s.enemies[k+7]==2||s.enemies[k+7]==3)){
                    float pace=s.enemyTiming[u+2]*20;
                    int limit=Math.Min(13,length-tick);
                    if(pace>.045f&&limit>0){
                        string prefix=unit+"|"+s.enemyMotionClips[j]+"|"+length+"|";
                        for(int f=1;f<=limit;f+=2){
                            float advance=f/pace;
                            if(advance>45 || (s.forecastDelay>0&&advance>=s.forecastDelay))break;
                            float[] window;
                            if(!bank.TryGetValue(prefix+(tick+f),out window)||window[5]<.58f)continue;
                            float delta=advance+window[4];
                            if(s.forecastDelay>0&&s.forecastDelay<=delta)continue;
                            float ox=sign*(s.footX-x),oy=s.footY-y;
                            float pad=.3f+Math.Min(.8f,delta*.02f);
                            if(ox+s.halfWidth+pad<window[0]||ox-s.halfWidth-pad>window[2]||
                                oy+s.bodyHeight+.65f<window[1]||oy-.65f>window[3])continue;
                            s.forecastDelay=(int)Math.Round(delta);s.windowConfidence=window[5];s.threatFrom=id;
                            break;
                        }
                    }
                }
                float[] q;bool exact=bank.TryGetValue(key,out q);
                if(!exact && !String.IsNullOrEmpty(s.enemyMotionClips[j]))bank.TryGetValue("*"+code,out q);
                float l,b,r,h,dt,belief;
                Learned m;
                history.TryGetValue(key,out m);
                if(q!=null){
                    l=q[0];b=q[1];r=q[2];h=q[3];dt=q[4];belief=q[5]*(exact?1f:.84f);
                    if(m!=null && m.observed>6){
                        float local=(m.hit+1f)/(m.observed+2f);
                        belief=belief*.73f+.27f*local;
                    }
                }else if(m!=null && m.hit>=1 && m.observed>=2 && m.hit*3>=m.observed){
                    l=m.l;b=m.b;r=m.r;h=m.t;dt=6;belief=(m.hit+1f)/(m.observed+2f);
                }else continue;
                if(belief<.43f||belief<=best)continue;
                float px=sign*(s.footX-x),py=s.footY-y;
                float v=s.vy*dt/60-.00556f*dt*dt;
                if(!s.grounded)py+=v;
                if(px+s.halfWidth+.37f<l||px-s.halfWidth-.37f>r||py+s.bodyHeight+.42f<b||py-.42f>h)continue;
                best=belief;s.forecastActor=id;s.expectedStrike=best;s.impactOffset=dt;
                if((s.enemies[k+7]==2||s.enemies[k+7]==3)&&(s.forecastDelay==0||s.forecastDelay>dt)){
                    s.forecastDelay=(int)Math.Round(dt);s.windowConfidence=belief;s.threatFrom=id;
                }
            }
        }
    }
    internal static partial class Pilot {
        static Anticipation timing=new Anticipation();
        static int Cover(State s){
            if(!Components.Clock||!Components.Dodge)return -1;
            if(s.expectedStrike<.45f||s.invulnerability||s.evasion||s.impactOffset>9.6f)return -1;
            int a=Array.IndexOf(s.enemyIds,s.forecastActor);
            if(a<0)return -1;
            float dx=BodyX(s,a)-s.footX;
            int side=dx>0?R:L;
            if(s.wallLeft)side=R;
            if(s.wallRight)side=L;
            if(s.dashReady && t-lastDodge>=9){
                lastDodge=t;timing.actions++;s.policyAction=Why="anticipate impact";
                return side|Dash;
            }
            if(!HoldResources(s) && s.expectedStrike>.58f && s.swapReady && s.shield<7 && t-lastSwap>38 && s.recoverable<1){
                lastSwap=t;timing.actions++;s.policyAction=Why="anticipate switch";return Swap|side;
            }
            if(s.expectedStrike>.6f&&s.grounded&&s.impactOffset>5.5f&&t-lastJump>22 && !s.ceiling){
                lastJump=t;timing.actions++;s.policyAction=Why="anticipate jump";return Jump|side;
            }
            return -1;
        }
    }
}
