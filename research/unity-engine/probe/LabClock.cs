// Isolated clock-domain experiment. Only the two policy timing sites and, optionally,
// CharacterInteraction can use this clock. No OS, platform, Unity global or input hook.
using System;
using System.Collections.Generic;
using System.Reflection;
using System.Diagnostics;
using System.Threading;
using System.IO;
using Characters;
using HarmonyLib;
using UnityEngine;
namespace SkulGym {
    internal static class LabClock {
        static readonly string policy=Environment.GetEnvironmentVariable("LAB_CLOCK")??"wall";
        static readonly bool paced=Environment.GetEnvironmentVariable("LAB_PACE")=="60";
        static long begin;
        static int anchor,active,changed,reads,policyReads,overruns;
        static float offset;
        static string filename;
        static int generation;
        internal static void Install(Harmony patches){
            if(policy!="interaction")return;
            foreach(var m in typeof(CharacterInteraction).GetMethods(BindingFlags.DeclaredOnly|BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Instance|BindingFlags.Static)){
                if((m.Name=="Interact"||m.Name=="InteractionKeyWasPressed"||m.Name=="InteractionKeyWasReleased")&&m.GetMethodBody()!=null)
                    patches.Patch(m,null,null,new HarmonyMethod(typeof(LabClock),"ReplaceClock"));
            }
            if(changed!=5)throw new InvalidOperationException("Unsupported interaction timer version "+changed);
        }
        internal static IEnumerable<CodeInstruction> ReplaceClock(IEnumerable<CodeInstruction> source){
            var live=AccessTools.PropertyGetter(typeof(Time),"realtimeSinceStartup");
            var clock=AccessTools.Method(typeof(LabClock),"InteractionTime");
            foreach(var item in source){
                if(item.Calls(live)){item.operand=clock;changed++;}
                yield return item;
            }
        }
        static float Since(){return offset+(Time.frameCount-anchor)/60f;}
        internal static float InteractionTime(){
            if(active==0)return Time.realtimeSinceStartup;
            reads++;return Since();
        }
        internal static float PolicyTime(){
            policyReads++;
            return active!=0&&policy!="wall"?Since():Time.realtimeSinceStartup;
        }
        internal static void Reset(string root){
            if(policy!="wall"&&policy!="agent"&&policy!="interaction")throw new ArgumentException("Unknown clock domain");
            active=0;reads=policyReads=overruns=0;begin=0;
            filename=Path.Combine(root,"time-"+(generation++).ToString("D3")+".tsv");
        }
        internal static void Frame(int t){
            if(t==0){
                anchor=Time.frameCount;offset=Time.realtimeSinceStartup;begin=Stopwatch.GetTimestamp();active=1;
            }else if(paced){
                long target=begin+(Time.frameCount-anchor)*Stopwatch.Frequency/60;
                long elapsed=Stopwatch.GetTimestamp();
                if(elapsed-target>Stopwatch.Frequency/60){
                    // No catch-up bursts after stalls. Never request extra engine updates.
                    overruns++;begin+=elapsed-target;
                }else if(elapsed<target){
                    while(true){
                        long left=target-Stopwatch.GetTimestamp();
                        if(left<=0)break;
                        if(left>Stopwatch.Frequency/500) Thread.Sleep(Math.Max(1,(int)(left*1000/Stopwatch.Frequency)-1));
                        else Thread.Yield();
                    }
                }
            }
        }
        internal static void End(){
            if(filename==null)return;
            File.WriteAllText(filename,"domain\tpaced\tclockSites\tpolicyReads\tinteractionReads\toverruns\tframes\n"+
                policy+"\t"+paced+"\t"+changed+"\t"+policyReads+"\t"+reads+"\t"+overruns+"\t"+(active!=0?Time.frameCount-anchor:0)+"\n");
            active=0;filename=null;
        }
    }
}
