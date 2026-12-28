using System;
using System.IO;
using UnityEngine;

namespace SkulGym {
    internal static class ExitSequence {
        struct Stamp {
            internal long offset;
            internal int frame,steps,pending,room;
            internal string kind;
        }
        static readonly Stamp[] receipt=new Stamp[12];
        static int used;
        static string policy;
        static bool watched,postpone;
        static object chapter;
        static bool same;
        internal static bool Begin(int pending,int tick,int room,object existing){
            if(!EventReceipt.Active)return false;
            string order=Environment.GetEnvironmentVariable("GYM_EXIT_ORDER");
            if(String.IsNullOrEmpty(order))return false;
            if(!NativeSlot.Enabled||!Application.isBatchMode||
               SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Null||
               Environment.GetEnvironmentVariable("PILOT_EVIDENCE_ONLY")!="yes"||
               Environment.GetEnvironmentVariable("GYM_OBSERVED_END")!="late"||
               (order!="now"&&order!="last")||watched)
                throw new InvalidOperationException("Unregistered shutdown comparison");
            policy=order;watched=true;chapter=existing;same=true;used=0;
            postpone=policy=="last"&&pending>0;
            Mark("selected",tick,room,pending);
            return postpone;
        }
        internal static void Mark(string kind,int tick,int room,int pending){
            if(!watched)return;
            Stamp record=new Stamp();
            record.kind=kind;record.offset=EventReceipt.Offset;
            record.frame=Time.frameCount;record.steps=tick;record.pending=pending;record.room=room;
            if(used>=receipt.Length)throw new InvalidOperationException("Exit trace overflow");
            receipt[used++]=record;
        }
        internal static void Same(object current){
            if(watched)same=System.Object.ReferenceEquals(current,chapter);
        }
        internal static void Finish(){
            if(!watched)return;
            string directory=Environment.GetEnvironmentVariable("PILOT_LOG");
            using(var f=new StreamWriter(new FileStream(Path.Combine(directory,"closing-order.tsv"),
                     FileMode.CreateNew,FileAccess.Write,FileShare.Read))){
                f.WriteLine("order\tdeferred\tsame\tevent\toffset\tunity\tcontrols\troom\tpending");
                for(int i=0;i<used;i++){
                    var r=receipt[i];
                    f.WriteLine(String.Join("\t",policy,postpone?1:0,same?1:0,r.kind,r.offset,r.frame,r.steps,r.room,r.pending));
                }
            }
            watched=false;postpone=false;chapter=null;
        }
    }
}
