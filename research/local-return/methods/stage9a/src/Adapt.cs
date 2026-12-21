using System;
using System.IO;
using UnityEngine;
namespace SkulGym {
    public sealed partial class State {public float adaptedRisk,policyRisk;}
#pragma warning disable 0649
    [Serializable] internal class Residual {
        public float[] coefficients;
        public static Residual current;
        internal static void Load(string path){
            current=String.IsNullOrEmpty(path)?null:JsonUtility.FromJson<Residual>(File.ReadAllText(path));
            if(current!=null && current.coefficients.Length!=36)throw new InvalidDataException("Invalid calibration");
        }
        internal static void Cues(State s,float[] row,float dx=0,float dy=0){
            float px=s.footX+dx,py=s.footY+dy;
            float nearHit=30,dist=15,overlap=0,volley=0;
            if(s.triggers!=null)for(int j=0;j<s.triggers.Length;j+=6){
                var a=s.triggers;
                float x=Math.Max(0,Math.Max(px-a[j+4],a[j+2]-px)-s.halfWidth);
                float y=Math.Max(0,Math.Max(py-a[j+5],a[j+3]-py-s.bodyHeight));
                float gap=x+y;
                if(a[j+1]>=-1&&gap<3){nearHit=Math.Min(nearHit,Math.Max(0,a[j+1]));dist=Math.Min(dist,gap);}
            }
            if(s.sweeps!=null)for(int j=0;j<s.sweeps.Length;j+=5){
                var a=s.sweeps;
                float x=Math.Max(0,Math.Max(px-a[j+2],a[j]-px)-s.halfWidth);
                float y=Math.Max(0,Math.Max(py-a[j+3],a[j+1]-py-s.bodyHeight));
                overlap=Math.Max(overlap,1-Math.Min(1,(x+y)/4));if(x+y<3)volley++;
            }
            row[0]=1-nearHit/30;row[1]=1-dist/15;row[2]=overlap;row[3]=Math.Min(1,volley/5);
            row[4]=s.dashReady?1:0;row[5]=s.swapReady?1:0;row[6]=s.skill1Ready?1:0;row[7]=s.skill2Ready?1:0;
        }
        float[] cue=new float[8];
        public float Evaluate(State s,float prior,float[] v,float x=0,float y=0){
            if(cue==null)cue=new float[8];Cues(s,cue,x,y);
            var w=coefficients;prior=Math.Min(.99999f,Math.Max(.00001f,prior));
            if(!Components.Clock)cue[0]=cue[1]=0;
            double z=w[0]+w[1]*Math.Log(prior/(1-prior));
            for(int i=0;i<8;i++)z+=w[i+2]*cue[i];
            z+=w[10]*v[0]+w[11]*v[4];
            for(int i=6;i<12;i++)z+=w[i+6]*v[i];
            for(int i=14;i<18;i++)z+=w[i+4]*v[i];
            z+=w[22]*v[20];
            for(int i=25;i<30;i++)z+=w[i-2]*v[i];
            z+=w[28]*s.bodyHeight+w[29]*s.halfWidth+w[30]*Math.Min(1f,s.shield/20);
            z+=w[31]*cue[0]*cue[1]+w[32]*cue[0]*cue[0]+w[33]*cue[2]*cue[2];
            z+=w[34]*v[14]*v[16]+w[35]*Math.Max(0,v[14]-.65f)*v[16];
            return (float)(1/(1+Math.Exp(-z)));
        }
    }
#pragma warning restore 0649
    internal static partial class Pilot {
        static readonly float[] local=new float[32];
        static float Hazard(State s,float x=0,float y=0){
            Risk.Features(s,local,x,y);
            float prior=Risk.model==null?1998f/215652f:Risk.model.Forward(local);
            float update=Residual.current==null?prior:Residual.current.Evaluate(s,prior,local,x,y);
            float mix=s.difficulty>=0?.85f:.30f;
            float value=timeline.Predict(s,local,x,y,prior*(1-mix)+update*mix);
            if(x==0&&y==0){s.risk=prior;s.adaptedRisk=update;s.policyRisk=value;DecisionStudy.Instant(prior,update,value);}
            return value;
        }
    }
}
