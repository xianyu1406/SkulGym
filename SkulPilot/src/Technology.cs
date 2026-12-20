using System;
using System.Collections.Generic;
using Hardmode.Darktech;
using HarmonyLib;
using Data;

namespace SkulGym {
    // Read the type of a visible, active machine. There is no save setter
    // here. Only the interact input on the public machine is permitted.
    internal static class Technology {
        static readonly System.Reflection.FieldInfo type=AccessTools.Field(typeof(DarktechMachine),"_darktech");
        internal static string Device(InteractiveObject obj){
            var machine=obj as DarktechMachine;
            if(machine==null||!machine.activated||type==null)return null;
            var item=(DarktechData)type.GetValue(machine);
            if(!GameData.HardmodeProgress.unlocked.GetData(item.type)||
                GameData.HardmodeProgress.activated.GetData(item.type))return null;
            return item.type.ToString();
        }
    }
    public sealed partial class State {
        public string[] deviceNames;
        public int machinesRequested,machinesConfirmed;
    }
    internal static partial class Pilot {
        static readonly HashSet<string> wantMachines=new HashSet<string>(
            (Environment.GetEnvironmentVariable("PILOT_DEVICE_NAMES")??"").Split(','),StringComparer.Ordinal);
        static readonly HashSet<string> pendingMachines=new HashSet<string>(),missedMachines=new HashSet<string>();
        static int deviceRoom=-1,deviceSince,deviceLast,deviceAttempts,devicePressed,deviceDone;
        static string deviceTarget;
        static void ResetDevices(){
            deviceRoom=-1;deviceSince=0;deviceLast=-200;deviceAttempts=devicePressed=deviceDone=0;
            pendingMachines.Clear();missedMachines.Clear();deviceTarget=null;
        }
        static void ReadDevices(State s){
            if(!NativeSlot.Enabled)return;
            if(s.tech!=null&&pendingMachines.Count>0){
                foreach(var value in s.tech)if(pendingMachines.Remove(value)){
                    deviceDone++;LogChoice(s,"confirmed technology "+value,true);
                }
            }
        }
        static int VisitDevice(State s){
            if(!NativeSlot.Enabled||s.deviceNames==null||s.chapter!="HardmodeCastle"||!Has(s.map,"DemonCastle"))return -1;
            if(s.room!=deviceRoom){deviceRoom=s.room;deviceTarget=null;missedMachines.Clear();deviceSince=t;}
            int at=-1;float best=float.PositiveInfinity;
            for(int i=0;i<s.objectCount;i++){
                var name=s.deviceNames[i];
                if(String.IsNullOrEmpty(name)||!wantMachines.Contains(name)||missedMachines.Contains(name)||
                    Usable(s,i)==0||s.prices[i]!=0||Array.IndexOf(s.tech,name)>=0)continue;
                float d=Math.Abs(s.footX-X(s,i))+1.4f*Math.Abs(s.footY-Y(s,i));
                if(name==deviceTarget)d-=4;
                if(d<best){at=i;best=d;}
            }
            if(at<0||t-birth>9400)return -1;
            var id=s.deviceNames[at];
            if(deviceTarget!=id){deviceTarget=id;deviceSince=t;deviceAttempts=0;}
            if(t-deviceSince>480||deviceAttempts>=3&&t-deviceLast>80){
                missedMachines.Add(id);LogChoice(s,"inaccessible technology "+id,true);
                deviceTarget=null;return 0;
            }
            Why="activate "+id;
            if(Popup(s,at)){
                if(t-deviceLast<75)return 0;
                var press=DoUse();
                if(press!=0){
                    deviceLast=t;deviceAttempts++;devicePressed++;
                    pendingMachines.Add(id);LogChoice(s,"request technology "+id,true);
                }
                return press;
            }
            float dx=X(s,at)-s.footX,dy=Y(s,at)-s.footY;
            if(Math.Abs(dy)>2.1f)return nav.Go(s,X(s,at),Y(s,at),true);
            return Dir(dx,.08f);
        }
    }
}
