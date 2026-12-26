using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Reflection.Emit;
using UnityEngine;
using HarmonyLib;

namespace SkulGym {
    // Passive comparison vs joining a physical and a virtual device at a single
    // legacy *read*. No OS input, synthetic completion, or result writes.
    internal static class LegacyDeviceStudy {
        static readonly string mode=Environment.GetEnvironmentVariable("LAB_KEY_AGGREGATE")??"";
        static StreamWriter trace;
        static int count;
        internal static void Hook(Harmony h){
            if(mode=="")return;
            if(!NativeSlot.Enabled||!Application.isBatchMode||
              SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Null||
              (mode!="audit"&&mode!="mapped"))throw new InvalidOperationException("Private device measurement");
            Type consumer=typeof(Level.LevelManager).Assembly.GetType("Runnables.Triggers.PressAnyKey",true);
            var method=AccessTools.DeclaredMethod(consumer,"Check");
            if(method==null||method.ReturnType!=typeof(bool))throw new MissingMethodException("Device consumer");
            h.Patch(method,transpiler:new HarmonyMethod(typeof(LegacyDeviceStudy),"Join"));
        }
        static IEnumerable<CodeInstruction> Join(IEnumerable<CodeInstruction> instructions){
            var original=AccessTools.PropertyGetter(typeof(UnityEngine.Input),"anyKey");
            var observe=AccessTools.Method(typeof(LegacyDeviceStudy),"Aggregate");
            if(original==null||observe==null)throw new MissingMethodException("Keyboard query");
            int seen=0;
            foreach(var code in instructions){
                yield return code;
                if(code.opcode!=OpCodes.Call||!object.Equals(code.operand,original))continue;
                seen++;
                yield return new CodeInstruction(OpCodes.Call,observe);
            }
            if(seen!=1)throw new InvalidOperationException("Unexpected keyboard read count");
        }
        internal static bool Aggregate(bool physical){
            int request=Bridge.ActiveUIInput;
            if(request<0)return physical;
            int tick=Time.frameCount;
            bool combined=DeviceAggregate.Read(physical,mode=="mapped",tick,Bridge.bindFrame,Bridge.sampled,request,Bridge.held);
            if(trace==null){
                var folder=Environment.GetEnvironmentVariable("PILOT_LOG");
                if(String.IsNullOrEmpty(folder)||!Path.IsPathRooted(folder))throw new InvalidOperationException("Trace folder");
                trace=new StreamWriter(new FileStream(Path.Combine(folder,"device.tsv"),FileMode.CreateNew,
                    FileAccess.Write,FileShare.Read),new System.Text.UTF8Encoding(false),32768);
                trace.WriteLine("row\tmode\tunity\tphysical\trequest\theld\tpressed\tsampled\tbinding\teffective");
            }
            trace.WriteLine(count+"\t"+mode+"\t"+tick+"\t"+(physical?1:0)+"\t"+request+"\t"+
               Bridge.held+"\t"+Bridge.pressed+"\t"+Bridge.sampled+"\t"+Bridge.bindFrame+"\t"+(combined?1:0));
            if(++count%300==1||combined)trace.Flush();
            return combined;
        }
        internal static void Close(){
            if(trace!=null){trace.Dispose();trace=null;}
            count=0;
        }
    }
}
