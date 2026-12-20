using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;
namespace SkulGym {
    internal static partial class Pilot {
        public static void AttributeTable(string[] args){
            var js=new JavaScriptSerializer();
            State first=new State{inscriptions=File.ReadAllLines(args[0])};SnapshotStats(first);
            foreach(var line in File.ReadLines(args[1])){
                var s=js.Deserialize<State>(line);
                SnapshotStats(s);
                var kit=new Kit(s);
                // The test program has no attached player component or learned residual.
                // Grade and keyword terms are reported separately from the manual prior.
                float[] prior=new float[9],grade=new float[9];int idx=0;
                foreach(var p in kit.pieces){
                    if(p!=null){
                        int g=Grade(p.rank);
                        grade[idx]=10+7*g+(g==3?7:0);
                        prior[idx]=p.direct-grade[idx]+(p.a==34||p.b==34?200:0);
                    }
                    idx++;
                }
                int omen=0;float sigil=0;
                for(int k=1;k<37;k++){
                    if(k==34){omen=kit.count[k];continue;}
                    sigil+=kit.KeyValue(k,kit.count[k]);
                }
                Console.WriteLine(js.Serialize(new{share=kit.m,prior=prior,grade=grade,keywords=sigil,omen=omen,control=kit.Score()}));
            }
        }
    }
    internal static class AttributeView {
        static void Main(string[] args){Pilot.AttributeTable(args);}
    }
}
