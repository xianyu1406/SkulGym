using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
namespace SkulGym {
    public sealed partial class State {
        public int observedWaves,extendedWaves;
        public float sustainedWindow;
    }
#pragma warning disable 0649
    [Serializable] internal class DurationBank {
        public int[] bins;
        public int window;
        public float[] values;
    }
#pragma warning restore 0649
    // A projection is relative to each on-screen cue's expected start. It is
    // separate from the actor's animation clock. Fall back to an instantaneous
    // contact if no recurrent stationary footprint has ever been measured.
    internal static class Persistence {
        static readonly Dictionary<int,float[]> lookup=new Dictionary<int,float[]>();
        public static int observed,extended;
        public static void Load(string model){
            lookup.Clear();observed=extended=0;
            if(String.IsNullOrEmpty(model))return;
            var file=Path.Combine(Path.GetDirectoryName(model),"persistence.json");
            if(!File.Exists(file))return;
            var data=JsonUtility.FromJson<DurationBank>(File.ReadAllText(file));
            if(data==null || data.window<2 || data.window>19 || data.bins==null || data.values==null ||
               data.values.Length!=data.bins.Length*data.window)throw new InvalidDataException("Stationary duration model");
            for(int i=0;i<data.bins.Length;i++){
                float[] p=new float[data.window];
                Array.Copy(data.values,i*p.Length,p,0,p.Length);
                bool useful=false;
                for(int j=0;j<p.Length;j++){
                    if(!(p[j]>=0&&p[j]<=1))throw new InvalidDataException("Invalid contact estimate");
                    if(j!=1&&p[j]>=.30f)useful=true;
                    if(p[j]<.18f)p[j]=0;
                }
                p[1]=Math.Max(.86f,p[1]);
                if(useful)lookup.Add(data.bins[i],p);
            }
        }
        public static float[] Match(State s,int index,float w,float h){
            if(s.triggerKinds==null||index>=s.triggerKinds.Length||lookup.Count==0)return null;
            var label=s.triggerKinds[index];
            if(label==null||!label.StartsWith("SweepAttack",StringComparison.Ordinal))return null;
            float[] priors;
            int bucket=(int)Math.Round(2.0*Math.Log(Math.Max(.25,4*(w*w+h*h)),2));
            observed++;
            if(!lookup.TryGetValue(bucket,out priors))return null;
            extended++;return priors;
        }
    }
}
