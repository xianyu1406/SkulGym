using System;
using System.IO;

namespace SkulGym {
    // Forecast residual damage conditional on the current proposal, when
    // the character could still dodge. Feature 0 starts at the current frame.
    [Serializable]
    internal sealed class Tactical {
#pragma warning disable 0649
        public int version;
        public float[] mean,scale,prices,a,b,c,d,e,f;
#pragma warning restore 0649
        [NonSerialized] float[] first,second,work;
        public void Validate(){
            if(version!=1||a.Length!=71*32||b.Length!=32||c.Length!=32*16||d.Length!=16||e.Length!=80||f.Length!=5||
                prices.Length!=16||scale.Length!=71||mean.Length!=71)throw new InvalidDataException("Tactical network dimensions");
            foreach(var layer in new[]{mean,scale,prices,a,b,c,d,e,f})foreach(float v in layer)
                if(float.IsInfinity(v)||float.IsNaN(v))throw new InvalidDataException("Non-finite tactical network");
            foreach(float z in scale)if(z<=0)throw new InvalidDataException("Tactical feature scale");
            first=new float[32];second=new float[16];work=new float[71];
        }
        static void Forward(float[] input,float[] kernel,float[] bias,float[] output,bool last){
            int n=bias.Length;
            Array.Copy(bias,output,n);
            int ix=0;
            for(int i=0;i<input.Length;i++){
                float value=input[i];for(int j=0;j<n;j++)output[j]+=value*kernel[ix++];
            }
            for(int j=0;j<n;j++)output[j]=last?(float)(1/(1+Math.Exp(-output[j]))):(float)Math.Tanh(output[j]);
        }
        public void Estimate(float[] state,float[] answer){
            for(int i=0;i<71;i++)work[i]=Math.Max(-4,Math.Min(4,(state[i]-mean[i])/scale[i]));
            Forward(work,a,b,first,false);Forward(first,c,d,second,false);Forward(second,e,f,answer,true);
        }
        public int Group(float[] v){
            return (v[20]>.5f?8:0)+(v[0]>.5f?4:0)+(v[12]>.18f?2:0)+(v[21]>.5f?1:0);
        }
        public float Exposure(float[] p){return 30*p[3]*Math.Min(1.1f,.5f+.6f*p[0]/Math.Max(.0001f,p[1]));}
    }
}
