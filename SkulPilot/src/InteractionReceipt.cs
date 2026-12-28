// Opt-in, private observation only. No replacement time source and no changed physics.
using System;
using System.Collections.Generic;
using System.Reflection;
using System.Reflection.Emit;
using System.IO;
using System.Globalization;
using Characters;
using HarmonyLib;
using UnityEngine;
using Watch=System.Diagnostics.Stopwatch;

namespace SkulGym {
    internal static class InteractionReceipt {
        static StreamWriter data;
        static string area;
        static bool installed;
        static long epoch;
        static int clocks,calls,current=-1,focus,room,mask,entries;
        static int[] sites=new int[4],gates=new int[4];
        static readonly string[] methods={"Update","Interact","InteractionKeyWasPressed","InteractionKeyWasReleased"};
        static readonly string[] wrappers={"UpdateReceiver","InteractReceiver","PressReceiver","ReleaseReceiver"};
        static readonly string[][] times={new string[0],new string[]{"Interact1","Interact2"},new string[]{"Press1","Press2"},new string[]{"Release1"}};
        internal static void Install(Harmony hooks){
            if(Environment.GetEnvironmentVariable("GYM_HANDLOG")!="read"||
               Environment.GetEnvironmentVariable("PILOT_EVIDENCE_ONLY")!="yes")return;
            if(!NativeSlot.Enabled||!Application.isBatchMode||
               SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Null||installed)
                throw new InvalidOperationException("Private hand log only");
            int found=0;
            foreach(MethodInfo m in typeof(CharacterInteraction).GetMethods(BindingFlags.Public|BindingFlags.NonPublic|
                          BindingFlags.Instance|BindingFlags.DeclaredOnly)){
                if(Array.IndexOf(methods,m.Name)<0||m.GetMethodBody()==null)continue;
                hooks.Patch(m,null,null,new HarmonyMethod(typeof(InteractionReceipt),"Observe"));
                found++;
            }
            if(found!=4||clocks!=5||calls!=4)throw new InvalidOperationException("Unexpected native interaction surface");
            for(int k=0;k<4;k++)if(sites[k]!=times[k].Length||gates[k]!=1)throw new InvalidOperationException("Mismatched call count");
            installed=true;
        }
        internal static IEnumerable<CodeInstruction> Observe(IEnumerable<CodeInstruction> input,MethodBase original){
            int kind=Array.IndexOf(methods,original.Name);
            if(kind<0)throw new InvalidOperationException("Missing interaction method");
            var get=AccessTools.PropertyGetter(typeof(Time),"realtimeSinceStartup");
            var act=AccessTools.Method(typeof(InteractiveObject),"InteractWith",new Type[]{typeof(Character)});
            foreach(var step in input){
                if(step.Calls(get)){
                    var name=times[kind][sites[kind]++];
                    step.operand=AccessTools.Method(typeof(InteractionReceipt),name);clocks++;
                }else if(step.opcode==OpCodes.Callvirt && step.Calls(act)){
                    step.opcode=OpCodes.Call;
                    step.operand=AccessTools.Method(typeof(InteractionReceipt),wrappers[kind]);
                    gates[kind]++;calls++;
                }
                yield return step;
            }
        }
        internal static void Begin(string dir){
            if(!installed)return;
            if(data!=null)throw new InvalidOperationException("Already observing");
            area=dir;epoch=Watch.GetTimestamp();current=-1;focus=room=mask=entries=0;
            data=new StreamWriter(new FileStream(Path.Combine(dir,"hand-events.tsv"),FileMode.CreateNew,FileAccess.Write,FileShare.Read),
                        new System.Text.UTF8Encoding(false),16384);
            data.WriteLine("seq\tat\ttick\tunity\troom\tkey\tfocus\tcode\ttarget\tseconds");
            UseCompletion.Start(dir);
            Stage("begin");
        }
        internal static void Issued(State s,int key){
            if(data==null)return;
            current=s.frame;focus=s.interacting;room=s.room;mask=key;
            UseCompletion.Issued(current,room,key,focus);
        }
        static void Write(string code,int target,string seconds){
            if(data==null)return;
            data.WriteLine(String.Join("\t",entries++,Watch.GetTimestamp()-epoch,current,Time.frameCount,room,mask,focus,code,target,seconds));
        }
        static float Sample(string site){
            float now=Time.realtimeSinceStartup;
            if(data!=null)Write(site,0,now.ToString("R",CultureInfo.InvariantCulture));
            return now;
        }
        static float Interact1(){return Sample("interact1");}
        static float Interact2(){return Sample("interact2");}
        static float Press1(){return Sample("press1");}
        static float Press2(){float now=Sample("press2");UseCompletion.Sampled(current,now);return now;}
        static float Release1(){return Sample("release1");}
        static void UpdateReceiver(InteractiveObject a,Character p){Receiver(a,p,"update");}
        static void InteractReceiver(InteractiveObject a,Character p){Receiver(a,p,"interact");}
        static void PressReceiver(InteractiveObject a,Character p){Receiver(a,p,"press");}
        static void ReleaseReceiver(InteractiveObject a,Character p){Receiver(a,p,"release");}
        static void Receiver(InteractiveObject a,Character p,string source){
            if(data==null){a.InteractWith(p);return;}
            int id=a==null?0:a.GetInstanceID();
            Write(source+"-in",id,"");
            a.InteractWith(p);
            Write(source+"-out",id,"");
            if(source=="press")UseCompletion.Returned(current,id);
        }
        internal static void Stage(string name){
            if(data==null)return;
            Write(name,0,"");
            UnityEngine.Debug.Log("[SkulGym study boundary] "+name+" "+current+" "+Time.frameCount);
        }
        internal static void Finish(){
            if(data==null)return;
            Stage("shutdown");
            UseCompletion.End();
            data.Dispose();data=null;
            using(var output=new StreamWriter(new FileStream(Path.Combine(area,"hand.count"),FileMode.CreateNew)))
                output.WriteLine(String.Join("\t",Watch.Frequency,current,clocks,calls,entries));
        }
    }
}
