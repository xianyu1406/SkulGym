// Only active displays. Never read the manufacturing list, future rolls or RNG.
using System;
using System.Collections.Generic;
using UnityEngine;
using Hardmode.Darktech;
using Data;
using HarmonyLib;

namespace SkulGym {
    internal static class Castle {
        static readonly System.Reflection.FieldInfo Display=AccessTools.Field(typeof(ManufacturingMachineInteractive),"_display");
        static readonly System.Reflection.FieldInfo Displays=AccessTools.Field(typeof(ManufacturingMachineInteractive),"_displays");
        static string Icon(SpriteRenderer x) {
            if(x==null || x.sprite==null || !x.enabled || !x.gameObject.activeInHierarchy || x.color.a<0.05f) return "";
            return x.sprite.name;
        }
        internal static void Read(State s,InteractiveObject[] objects){
            if(s.chapter!="HardmodeCastle" && s.chapter!="Castle")return;
            s.darkQuartz=GameData.Currency.darkQuartz.balance;
            s.displayIcons=new string[objects.Length];
            if(NativeSlot.Enabled)s.deviceNames=new string[objects.Length];
            for(int i=0;i<objects.Length;i++){
                if(NativeSlot.Enabled)s.deviceNames[i]=Technology.Device(objects[i]);
                var obj=objects[i] as ManufacturingMachineInteractive;
                if(obj==null) continue;
                var center=Display.GetValue(obj) as SpriteRenderer;
                var set=Displays.GetValue(obj) as SpriteRenderer[];
                s.displayIcons[i]=Icon(center);
                if(set!=null && set.Length==3 && Icon(set[1])!="")s.displayIcons[i]=Icon(set[1]);
            }
        }
    }
}

