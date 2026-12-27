using System;
using System.Collections.Generic;
using System.Reflection;
using System.Reflection.Emit;
using UnityEngine;
using HarmonyLib;

using Level;
namespace SkulGym {
    [Serializable]
    internal sealed class TerminalEvidence {
        public int controls,queries,physical,committed,virtualOnly,firstVirtual=-1,firstMask;
    }
    // Keep the physical read. Merge only a committed same-frame key during a
    // private native result UI request. No output to the operating system.
    internal static class TerminalInput {
        static CampaignView origin;
        internal static TerminalEvidence stats=new TerminalEvidence();
        internal static void Begin(CampaignView view){origin=view;stats=new TerminalEvidence();}
        internal static void Install(Harmony h){
            if(!NativeSlot.Enabled)return;
            Type consumer=typeof(Level.LevelManager).Assembly.GetType("Runnables.Triggers.PressAnyKey",true);
            var method=AccessTools.DeclaredMethod(consumer,"Check");
            if(method==null||method.ReturnType!=typeof(bool))throw new MissingMethodException("Device consumer");
            h.Patch(method,transpiler:new HarmonyMethod(typeof(TerminalInput),"Join"));
        }
        static IEnumerable<CodeInstruction> Join(IEnumerable<CodeInstruction> instructions){
            var original=AccessTools.PropertyGetter(typeof(UnityEngine.Input),"anyKey");
            var observe=AccessTools.Method(typeof(TerminalInput),"Aggregate");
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
            bool key=DeviceAggregate.HasInput(Time.frameCount,Bridge.bindFrame,Bridge.sampled,request,Bridge.held);
            stats.queries++;
            if(physical)stats.physical++;
            if(key)stats.committed++;
            if(key&&!physical&&stats.virtualOnly++==0){
                stats.firstVirtual=stats.controls-1;
                stats.firstMask=Bridge.held;
            }
            return physical||key;
        }
        // Only hands control to the game's UI. The importer still checks the
        // event, current fight, unmodified export and independent reload.
        internal static bool ExistingCredit(LevelManager level,int selected,int frame,int defeat){
            if(!NativeSlot.Enabled||origin==null||!origin.continued||!origin.mirrorMode||
               !origin.normalEnding||origin.selectedMirror!=selected||origin.mirrorWins<=0||
               selected<0||origin.highestMirror<selected||defeat<=0||defeat>frame||
               String.IsNullOrEmpty(Bridge.WinOrigin)||level==null||level.currentChapter==null||
               level.currentChapter.type!=Chapter.Type.HardmodeChapter6||
               origin.chapterIndex!=(int)level.currentChapter.type||level.player==null||
               level.player.health==null||level.player.health.dead)return false;
            return Data.GameData.HardmodeProgress.clearedCount==origin.mirrorWins&&
                Data.GameData.HardmodeProgress.clearedLevel==origin.highestMirror&&
                Data.GameData.HardmodeProgress.instance.demonCastleDefense.emperorCleared;
        }
    }
}
