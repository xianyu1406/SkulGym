using System;
namespace SkulGym {
#pragma warning disable 0649
    [Serializable] internal sealed class ForecastNet {
        public int version;
        public int[] dimensions;
        public float[] w0,b0,w1,b1,w2,b2;
        [NonSerialized] float[] a,b;
        static void Layer(float[] input,float[] kernel,float[] bias,float[] output,bool relu){
            for(int i=0,p=0;i<output.Length;i++){
                float y=bias[i];
                for(int j=0;j<input.Length;j++)y+=kernel[p++]*input[j];
                output[i]=relu?Math.Max(0,y):(float)(1/(1+Math.Exp(-y)));
            }
        }
        public void Forward(float[] input,float[] probability){
            if(a==null)a=new float[48];if(b==null)b=new float[24];
            if(input.Length!=64||probability.Length!=4)throw new ArgumentException("forecast shape");
            Layer(input,w0,b0,a,true);Layer(a,w1,b1,b,true);Layer(b,w2,b2,probability,false);
        }
        public bool Ready(){
            return version==1&&dimensions!=null&&dimensions.Length==4&&dimensions[0]==64&&dimensions[1]==48&&dimensions[2]==24&&dimensions[3]==4&&
                w0.Length==3072&&w1.Length==1152&&w2.Length==96&&b0.Length==48&&b1.Length==24&&b2.Length==4;
        }
    }
#pragma warning restore 0649
}
