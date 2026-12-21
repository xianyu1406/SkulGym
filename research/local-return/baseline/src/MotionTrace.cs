using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;

namespace SkulGym {
    public sealed partial class State {
        public string[] enemyBodies;
    }
    // Optional dense training stream. One fixed-width row per nearby threat, at game tick precision.
    // Data are written only during selected research runs. There is no feedback into the controller.
    internal sealed class MotionTrace : IDisposable {
        readonly StreamWriter lexicon;
        readonly BinaryWriter output;
        readonly Dictionary<string,int> tokens=new Dictionary<string,int>();
        internal static bool enabled=Environment.GetEnvironmentVariable("PILOT_MOTIONLOG")=="yes";
        internal MotionTrace(string path){
            output=new BinaryWriter(new DeflateStream(File.Open(Path.Combine(path,"motion.raw.deflate"),FileMode.CreateNew,FileAccess.Write,FileShare.Read),CompressionMode.Compress));
            lexicon=new StreamWriter(Path.Combine(path,"motion.names"),false);
        }
        public void Dispose(){output.Dispose();lexicon.Dispose();}
        int Id(string value){
            if(String.IsNullOrEmpty(value))return 0;
            int token;
            if(!tokens.TryGetValue(value,out token)){
                token=tokens.Count+1;tokens.Add(value,token);
                lexicon.WriteLine(value.Replace("\r"," ").Replace("\n"," "));
            }
            return token;
        }
        void W(float v){output.Write(v);}
        void B(bool v){W(v?1f:0f);}
        public void Add(State s,int mask,string action) {
            int k=0;var u=s.enemies;
            for(int j=0;j<s.enemyCount;j++,k+=13){
                int kind=(int)u[k+7];
                if(kind==5||kind==7||u[k+4]<=0)continue;
                float dx=u[k],dy=u[k+1];
                bool hero=kind==2 || kind==3;
                if(!hero&&(j>2 || Math.Abs(dx)>9 || Math.Abs(dy)>5 || s.frame%2!=0 && s.hits==null))continue;
                int eid=s.enemyIds[j];
                W(s.frame);W(s.room);W(s.difficulty);W(kind);
                W(eid);W(Id(s.enemyBodies[j]));W(Id(s.enemyMotionClips[j]));W(Id(s.enemyMotions[j]));
                W(s.x+dx);W(s.y+dy);W(u[k+2]);W(u[k+3]);
                W(u[k+4]);W(u[k+5]);W(u[k+6]);W(u[k+10]);
                W(u[k+11]);W(u[k+12]);W(u[k+8]);W(u[k+9]);
                W(s.enemyTiming[j*3]);W(s.enemyTiming[j*3+1]);W(s.enemyTiming[j*3+2]);W(s.enemyShields[j]);
                W(s.footX);W(s.footY);W(s.vx);W(s.vy);
                W(s.halfWidth);W(s.bodyHeight);W(s.facing);B(s.grounded);
                W(s.hp);W(s.shield);W(s.taken);W(s.damage);
                W(Id(s.skull));W(Id(s.actionType));W(Id(s.motionClip));W(s.motionTime);
                B(s.dashReady);W(s.dashCd);B(s.swapReady);B(s.invulnerability||s.evasion);
                W(mask);W(Id(action));W(s.policyRisk);W(s.predictedLoss);
                bool sweep=false;float x1=0,x2=0,y1=0,y2=0;
                var v=s.sweeps;
                if(v!=null)for(int i=0;i<v.Length;i+=5){
                    if((int)v[i+4]!=eid)continue;
                    if(!sweep){x1=v[i];y1=v[i+1];x2=v[i+2];y2=v[i+3];sweep=true;}
                    else{x1=Math.Min(x1,v[i]);y1=Math.Min(y1,v[i+1]);x2=Math.Max(x2,v[i+2]);y2=Math.Max(y2,v[i+3]);}
                }
                W(x1);W(y1);W(x2);W(y2);
                float eta=99;int tag=0;x1=y1=x2=y2=0;
                v=s.triggers;
                if(v!=null)for(int i=0;i<v.Length;i+=6){
                    if((int)v[i]!=j||v[i+1]<-1||v[i+1]>=eta)continue;
                    eta=v[i+1];tag=Id(s.triggerKinds[i/6]);x1=v[i+2];y1=v[i+3];x2=v[i+4];y2=v[i+5];
                }
                W(x1);W(y1);W(x2);W(y2);W(eta);W(tag);
                float value=0;int attack=0;
                if(s.hits!=null)foreach(string h in s.hits){
                    var f=h.Split('|');if(f.Length<6||f[1]!=eid.ToString())continue;
                    float a;if(float.TryParse(f[5],System.Globalization.NumberStyles.Float,System.Globalization.CultureInfo.InvariantCulture,out a))value+=a;
                    attack=Id(f[3]!=""?f[3]:f[2]+"/"+f[4]);
                }
                W(value);W(attack);B(s.invulnerability);B(s.evasion);W(s.maxHp);W(s.projectileCount);
            }
        }
    }
    internal static partial class Pilot {
        static MotionTrace motionLog;
        static void ResearchMotion(State s,int mask){
            if(!MotionTrace.enabled||s.blocked||s.dialogue||s.hp<=0||s.enemyCount<=0||s.enemyTiming==null)return;
            if(motionLog==null)motionLog=new MotionTrace(folder);
            motionLog.Add(s,mask,Why);
        }
    }
}
