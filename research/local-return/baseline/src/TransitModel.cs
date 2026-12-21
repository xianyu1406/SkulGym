using System;
using System.IO;
namespace SkulGym {
    [Serializable]
    internal sealed class TransitModel {
#pragma warning disable 0649
        public int version,hidden,width,members;
        public float[] mean,scale,a,b,c,d;
#pragma warning restore 0649
        [NonSerialized] float[] latent;
        public void Check(){
            if(version!=1||width!=43||hidden!=20||members!=5||mean.Length!=width||scale.Length!=width||
                a.Length!=width*hidden*members||b.Length!=hidden*members||
                c.Length!=hidden*members*3||d.Length!=3*members)throw new InvalidDataException("Traversal model shape");
            foreach(var weights in new[]{mean,scale,a,b,c,d})
                foreach(float value in weights)if(float.IsNaN(value)||float.IsInfinity(value))throw new InvalidDataException("Non-finite terrain weight");
            foreach(float value in scale)if(value<=0)throw new InvalidDataException("Invalid terrain scale");
            latent=new float[hidden];
        }
        static float Prob(float e){return (float)(1/(1+Math.Exp(-Math.Max(-30,Math.Min(30,e)))));}
        public void Predict(float[] x,out float miss,out float loss,out float delay){
            // x is a caller-owned temporary feature vector.
            for(int i=0;i<width;i++)x[i]=Math.Max(-3.5f,Math.Min(3.5f,(x[i]-mean[i])/scale[i]));
            miss=loss=delay=0;
            for(int m=0;m<members;m++){
                Array.Copy(b,m*hidden,latent,0,hidden);
                int slot=m*hidden*width;
                for(int i=0;i<width;i++){
                    float value=x[i];
                    for(int h=0;h<hidden;h++)latent[h]+=a[slot++]*value;
                }
                float p=d[m*3],q=d[m*3+1],r=d[m*3+2];
                slot=m*hidden*3;
                for(int k=0;k<hidden;k++){
                    float z=(float)Math.Tanh(latent[k]);
                    p+=z*c[slot++];q+=z*c[slot++];r+=z*c[slot++];
                }
                miss+=Prob(p);loss+=Prob(q);delay+=Prob(r);
            }
            miss/=members;loss/=members;delay/=members;
        }
    }
}
