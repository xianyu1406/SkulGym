using System;
using System.IO;
namespace SkulGym {
    [Serializable]
    internal sealed class ImpactForecast {
#pragma warning disable 0649
        public int version;
        public int[] bounds,tracked;
        public float[] mean,scale,a,b,c,d,e,f;
#pragma warning restore 0649
        [NonSerialized]float[] v,h1,h2;
        internal void Prepare(){
            if(version!=1||a.Length!=79*48||b.Length!=48||c.Length!=48*24||d.Length!=24||e.Length!=24*6||f.Length!=6||
               mean.Length!=79||scale.Length!=79||bounds.Length!=6||tracked.Length!=17)
                throw new InvalidDataException("Impact forecast dimensions");
            foreach(var row in new[]{mean,scale,a,b,c,d,e,f})foreach(float n in row)if(float.IsInfinity(n)||float.IsNaN(n))throw new InvalidDataException("Invalid weights");
            foreach(float n in scale)if(n<=0)throw new InvalidDataException("Nonpositive scale");
            foreach(int i in tracked)if(i<0||i>39)throw new InvalidDataException("Bad index");
            int last=0;foreach(int n in bounds){if(n<=last||n>48)throw new InvalidDataException("Clock order");last=n;}
            v=new float[79];h1=new float[48];h2=new float[24];
        }
        static void Layer(float[] x,float[] w,float[] bias,float[] y,bool final){
            Array.Copy(bias,y,y.Length);
            int p=0;
            for(int i=0;i<x.Length;i++){
                float z=x[i];
                for(int j=0;j<y.Length;j++)y[j]+=z*w[p++];
            }
            for(int j=0;j<y.Length;j++)y[j]=final?(float)(1/(1+Math.Exp(-Math.Max(-18,Math.Min(18,y[j]))))):(float)Math.Tanh(y[j]);
        }
        internal void Estimate(float[] x,float[] probability) {
            for(int i=0;i<79;i++)v[i]=Math.Min(4,Math.Max(-4,(x[i]-mean[i])/scale[i]));
            Layer(v,a,b,h1,false);Layer(h1,c,d,h2,false);Layer(h2,e,f,probability,true);
        }
        // Convert conditional risk to the probability of a first observed
        // impact in each interval. Later hazards do not count an earlier hit twice.
        internal void Clock(float[] probability,float[] cumulative){
            int pos=0;float survival=1;cumulative[0]=0;
            for(int j=0;j<6;j++){
                int at=bounds[j],len=at-pos;
                double ratio=Math.Pow(Math.Max(.000001,1-probability[j]),1.0/len);
                while(pos<at){survival*=(float)ratio;cumulative[++pos]=1-survival;}
            }
        }
        internal static int Start(float[] curve,int duration,int maxDelay,float riskAversion,out float margin){
            int span=Math.Max(4,Math.Min(duration,35)),choice=0;
            float first=curve[span],best=first;
            for(int delay=1;delay<=Math.Min(maxDelay,48-span);delay++){
                // Charge for becoming exposed before takeoff as well as
                // uncertainty in the future position of the attacker.
                float covered=curve[delay+span]-curve[delay];
                float score=covered-(.65f+riskAversion)*curve[delay]-.0011f*delay;
                if(score>best){choice=delay;best=score;}
            }
            margin=best-first;
            return choice;
        }
    }
}
