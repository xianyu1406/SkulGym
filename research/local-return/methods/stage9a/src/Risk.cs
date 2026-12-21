using System;
using System.IO;
using System.Globalization;

namespace SkulGym {
    #pragma warning disable 0649 // fields populated by JsonUtility
    [Serializable] internal class RiskNetwork {
        public int version;
        public int[] dimensions;
        public float[] w0,b0,w1,b1,w2,b2;
        [NonSerialized] float[] h0=new float[32],h1=new float[16];
        public float Forward(float[] x){long clock=DecisionStudy.Enter();Components.risk++;
            if(h0==null){h0=new float[32];h1=new float[16];}
            for(int i=0,k=0;i<32;i++){
                float u=b0[i];for(int j=0;j<32;j++)u+=x[j]*w0[k++];
                h0[i]=u>0?u:0;
            }
            for(int i=0,k=0;i<16;i++){
                float u=b1[i];for(int j=0;j<32;j++)u+=h0[j]*w1[k++];
                h1[i]=u>0?u:0;
            }
            float logit=b2[0];for(int j=0;j<16;j++)logit+=h1[j]*w2[j];
            float probability=(float)(1/(1+Math.Exp(-logit)));DecisionStudy.Exit(0,clock);return probability;
        }
        public bool Ready(){
            return version==1&&dimensions!=null&&dimensions.Length==4&&w0.Length==1024&&b0.Length==32&&w1.Length==512&&b1.Length==16&&w2.Length==16&&b2.Length==1;
        }
    }
    #pragma warning restore 0649
    // Same geometric and motion features as learning/extract.py. No room identifier, enemy name or seed.
    internal static class Risk {
        internal static RiskNetwork model;
        internal static bool enabled;
        static readonly float[] vec=new float[32];
        static readonly string[] verbs={"attack","shoot","charge","cast","dash","throw","swing","slam","fire","punch","slash","strike","skill","rush","smash","bomb","leap","sweep","jump"};
        static float Sat(float a){return a<0?0:a>1?1:a;}
        static float Length(float a,float b){return (float)Math.Sqrt(a*a+b*b);}
        public static void Features(State s,float[] v,float stepX=0,float stepY=0){
            float px=s.footX+stepX,py=s.footY+s.bodyHeight*.5f+stepY;
            float w=s.halfWidth,h=s.bodyHeight*.5f,vx=s.vx/60,vy=s.vy/60;
            float ox=s.x-px,oy=s.y-py;
            v[0]=s.grounded?0:1;v[1]=Math.Max(-1,Math.Min(1,s.vy/15));v[2]=Sat(Math.Abs(s.vx)/8);
            v[3]=s.wallLeft||s.wallRight?1:0;
            v[4]=s.actionType=="Skill"||s.actionType=="BasicAttack"||s.actionType=="JumpAttack"||s.actionType=="Swap"?1:0;
            v[5]=s.airJumpCount>0?1:0;
            var a=s.projectiles;
            float closest=6,future=6,eta=16,closing=0;
            int count=0,cross=0;
            for(int j=0;j<a.Length;j+=6){
                float x=a[j]+ox,y=a[j+1]+oy;
                if(Math.Abs(x)>12||Math.Abs(y)>10)continue;
                float dx=a[j+2]-vx,dy=a[j+3]-vy,r=Math.Min(.94f,Math.Max(.11f,a[j+4]*.74f));
                float d=Length(Math.Max(0,Math.Abs(x)-w),Math.Max(0,Math.Abs(y)-h))-r;
                if(d<5){count++;cross|=x<0?1:2;}
                closest=Math.Min(closest,d);
                float time=Math.Min(14,Math.Max(0,-(x*dx+y*dy)/(.000001f+dx*dx+dy*dy)));
                float miss=Length(Math.Max(0,Math.Abs(x+time*dx)-w),Math.Max(0,Math.Abs(y+time*dy)-h))-r;
                if(miss<future){future=miss;eta=time;}
                closing=Math.Max(closing,(d-miss)/5);
            }
            if(!Components.Clock){future=closest;eta=16;closing=0;}
            v[6]=Sat(1-closest/6);v[7]=Sat(1-future/3);v[8]=Sat(1-eta/16);v[9]=Sat(count/5f);v[10]=Sat(closing);
            var e=s.enemies;var b=s.enemyBoxes;
            float density=0,near=0,advance=0,phase=0,strike=0,target=0,rush=0,rx=0,ry=0,boss=0,speed=0,ranged=0,height=0,swing=0,crowd=0,frozen=0;
            float first=0,second=0,third=0;
            for(int i=0;i<e.Length/13;i++){
                int k=i*13;
                if(e[k+4]<.01f || e[k+7]==5 ||e[k+7]==7)continue;
                float x=e[k]+ox,y=e[k+1]+oy+e[k+9]*.5f,hw=e[k+8]*.5f,hh=e[k+9]*.5f;
                if(b!=null && i*4+3<b.Length&&b[4*i+2]-b[4*i]>.05f){
                    x=(b[4*i]+b[4*i+2])*.5f-px;y=(b[4*i+1]+b[4*i+3])*.5f-py;
                }
                float dx=Math.Max(0,Math.Abs(x)-hw-w),dy=Math.Max(0,Math.Abs(y)-hh-h);
                float dist=Length(dx,dy),loc=Sat(1-dist/7);
                if(loc>0){near++;density+=loc;}
                if(dist<1.15f)crowd++;
                if(dist>13)continue;
                string clip=s.enemyMotionClips[i]??"";
                bool hit=false;
                if(clip.Length>0)foreach(string z in verbs)if(clip.IndexOf(z,StringComparison.OrdinalIgnoreCase)>=0){hit=true;break;}
                float stage=Sat(e[k+10]),nx=Sat(1-dx/6),ny=Sat(1-dy/2.3f);
                bool facing=x*e[k+6]<=0;
                float app=Sat((x<0?1:-1)*e[k+2]/12);
                float power=nx*ny*(hit?1:.25f)*(facing?.9f:.57f)*(e[k+11]==0?1:.25f);
                if(power>first){
                    third=second;second=first;first=power;phase=stage;rx=nx;ry=ny;height=Math.Max(-1,Math.Min(1,y/4));
                }else if(power>second){third=second;second=power;}
                else if(power>third)third=power;
                advance=Math.Max(advance,loc*app);
                speed=Math.Max(speed,loc*Sat(Length(e[k+2],e[k+3])/15));
                if(hit){
                    strike=Math.Max(strike,loc);
                    target=Math.Max(target,nx*ny*(facing?1:.25f));
                    rush=Math.Max(rush,ny*app*Sat(1-dx/10));
                    swing=Math.Max(swing,nx*ny*(1-Math.Abs(.5f-stage)*2));
                    if(dist>3)ranged++;
                }
                if(e[k+7]==2||e[k+7]==3)boss=1;
                if(e[k+11]!=0)frozen=Math.Max(frozen,loc);
            }
            v[11]=Sat(density/4);v[12]=Sat(near/6);v[13]=advance;v[14]=phase;v[15]=strike;v[16]=target;v[17]=rush;v[18]=rx;v[19]=ry;
            v[20]=boss;v[21]=Sat(e.Length/130f);v[22]=speed;v[23]=Sat(ranged/3);v[24]=height;v[25]=second;v[26]=third;v[27]=swing;
            v[28]=Sat(crowd/3);v[29]=cross==3?1:0;v[30]=frozen;v[31]=Sat(-s.vy/14);
        }
        public static float Predict(State s,float dx=0,float dy=0){
            if(model==null)return DecisionStudy.cell=="risk-out"?1998f/215652f:0;
            Features(s,vec,dx,dy);
            return model.Forward(vec);
        }
    }
}
