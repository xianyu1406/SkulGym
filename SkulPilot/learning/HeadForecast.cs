using System;
using System.Collections.Generic;
namespace SkulGym {
#pragma warning disable 0649
    // Utility is identifiable only through contrasts between the two equipped heads.
    [Serializable] internal sealed class HeadForecast {
        public int version,ranks,effects;
        public string[] heads;
        public int[] seedSupport,roomSupport;
        public float[] coeff,opening;
        internal void Validate(){
            if(version!=1 || ranks!=6 || effects!=14 || opening==null || opening.Length!=12 ||
               heads==null || heads.Length==0 || heads.Length!=seedSupport.Length || heads.Length!=roomSupport.Length ||
               coeff.Length!=3*(ranks+effects*heads.Length))throw new InvalidOperationException("Rotation observations");
            foreach(float z in coeff)if(float.IsNaN(z)||float.IsInfinity(z))throw new InvalidOperationException("Invalid role coefficient");
        }
        internal int Code(string name){
            if(String.IsNullOrEmpty(name))return -1;
            int j=name.LastIndexOf('_');
            if(j>=0 && j<name.Length-1){
                int n;if(Int32.TryParse(name.Substring(j+1),out n))name=name.Substring(0,j);
            }
            return Array.IndexOf(heads,name.ToLowerInvariant());
        }
        internal float Reliability(int h){
            if(h<0)return 0;
            int n=seedSupport[h],k=roomSupport[h];
            if(n<2)return 0;
            return (float)Math.Sqrt((float)n/(n+3)*(float)k/(k+28));
        }
        internal struct Scene {
            public int chapter,count,kind;
            public float distance,armor,life;
            public float scarcity;
        }
        internal struct Outcome {
            public float gain,hurt,health;
            public void Add(float[] w,int i,float x){
                gain+=x*w[3*i];hurt+=x*w[3*i+1];health+=x*w[3*i+2];
            }
            internal float Reward(float scarcity){
                return gain-(1.35f+scarcity)*hurt+(3+2*scarcity)*health;
            }
        }
        internal Outcome Rate(int head,int grade,bool entering,Scene c){
            var v=new Outcome();
            float g=(grade-1.5f)/1.5f,d=Math.Max(0,Math.Min(1,c.distance/5)),m=Math.Min(1,Math.Max(0,(c.count-1)*.5f));
            float elite=c.kind>=2?1:0,chapter=(c.chapter-3)*.5f;
            float start=entering?1:0;
            v.Add(coeff,0,1.5f*g);v.Add(coeff,1,g*elite);v.Add(coeff,2,.9f*g*start);
            v.Add(coeff,3,.8f*g*chapter);v.Add(coeff,4,.7f*g*d);v.Add(coeff,5,.75f*g*m);
            if(entering){
                v.Add(opening,0,3);v.Add(opening,1,d);v.Add(opening,2,elite);v.Add(opening,3,m);
            }
            if(head<0)return v;
            int i=ranks+head*effects;
            v.Add(coeff,i,1.4f);v.Add(coeff,i+1,g);v.Add(coeff,i+2,elite);
            if(c.kind==3)v.Add(coeff,i+3,.65f);
            v.Add(coeff,i+4,.9f*chapter);v.Add(coeff,i+5,1.15f*start);v.Add(coeff,i+6,d*1.45f);
            v.Add(coeff,i+7,m*1.25f);v.Add(coeff,i+8,.75f*Math.Max(0,Math.Min(1,c.armor*6)));
            v.Add(coeff,i+9,c.life-.75f);v.Add(coeff,i+10,start*elite);v.Add(coeff,i+11,.7f*start*chapter);
            v.Add(coeff,i+12,.8f*g*start);v.Add(coeff,i+13,.8f*start*d);
            return v;
        }
    }
#pragma warning restore 0649
    internal sealed class ExchangePlanner {
        internal struct Estimate {
            public float stayA,stayB,intoA,intoB,discount;
        }
        // Each step represents one measured 96-tick window.
        // State is the active slot and remaining swap lock. After the entry window
        // ends, use that head's sustained outcome until the next opportunity.
        readonly float[] value=new float[12],buffer=new float[12];
        internal float Advantage(Estimate e,int dwell,int horizon,float forfeit){
            if(dwell<1||dwell>6||horizon<=0||horizon>14)throw new ArgumentOutOfRangeException();
            Array.Clear(value,0,value.Length);
            var f=value;var b=buffer;
            float delta=0;
            for(int h=horizon;h>=1;h--){
                float keep=e.stayA+e.discount*f[0],other=e.stayB+e.discount*f[6];
                float swap=e.intoB+e.discount*f[6+dwell-1]-(h==1?forfeit:0);
                float back=e.intoA+e.discount*f[dwell-1];
                delta=swap-keep;
                b[0]=Math.Max(keep,swap);b[6]=Math.Max(other,back);
                for(int i=1;i<dwell;i++){
                    b[i]=e.stayA+e.discount*f[i-1];
                    b[i+6]=e.stayB+e.discount*f[i+5];
                }
                var u=f;f=b;b=u;
            }
            return delta;
        }
        internal float Smooth(Estimate e,float dwell,float loss){
            dwell=Math.Max(1,Math.Min(6,dwell));
            int lo=(int)dwell,hi=Math.Min(6,lo+1);
            float a=Advantage(e,lo,9,loss),b=Advantage(e,hi,9,loss);
            return a+(b-a)*(dwell-lo);
        }
    }
}
