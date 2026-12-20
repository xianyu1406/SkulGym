using System;
using Data;
namespace SkulGym {
    // One executable, four pre-registered conditions. The budget and starting
    // scenario are independent of the condition. Default play enables all.
    internal static class Components {
        public static readonly string Arm=Environment.GetEnvironmentVariable("PILOT_ABLATION")??"full";
        public static bool Neural {get{return Arm!="no-neural";}}
        public static bool Clock {get{return Arm!="no-time";}}
        public static bool Dodge {get{return Arm!="no-dodge";}}
        public static int risk,forecasts,placement,timing,dodgeButtons,combatRequests,redirects,damageFrames;
        static int ticks,st,noncombat,room,heading,changes,locked,moved,deflection,sameSite,attack,stallAge,stallPeak;
        static float lastX,lastY,totalX,totalY;
        public static void Clear(){
            if(Arm!="full" && Neural && Clock && Dodge)throw new ArgumentException("Invalid ablation mode");
            risk=forecasts=placement=timing=dodgeButtons=combatRequests=redirects=damageFrames=0;
            ticks=st=noncombat=room=heading=changes=locked=moved=deflection=sameSite=attack=stallAge=stallPeak=0;
            totalX=totalY=lastX=lastY=0;
        }
        public static void Watch(State s,int command,bool combatDodge){
            ticks++;bool input=s.hp>0&&!s.blocked&&!s.dialogue&&!String.IsNullOrEmpty(s.map);
            if(input){
                if(s.combat)st++;else noncombat++;
                if(room==s.room){
                    float dx=s.footX-lastX,dy=s.footY-lastY;
                    if(Math.Abs(dx)<2.5f && Math.Abs(dy)<2.5f){totalX+=Math.Abs(dx);totalY+=Math.Abs(dy);}
                    if((command&3)!=0){
                        int side=command&3;if(heading!=0&&heading!=side){changes++;if(!s.combat)deflection++;}
                        heading=side;moved++;
                        if(Math.Abs(dx)<.008f&&Math.Abs(dy)<.008f&&s.grounded){sameSite++;stallAge++;stallPeak=Math.Max(stallPeak,stallAge);}
                        else stallAge=0;
                    }else stallAge=0;
                }else {heading=0;stallAge=0;}
                room=s.room;lastX=s.footX;lastY=s.footY;
                if((command&(64|128|256|1024))!=0)attack++;
            }else{heading=0;stallAge=0;}
            if((command&32)!=0){dodgeButtons++;if(combatDodge)combatRequests++;}
        }
        public static void Report(State s){
            s.variant=Arm;
            s.treatmentFlags=(Neural?1:0)|(Clock?2:0)|(Dodge?4:0);
            s.playSeconds=GameData.Progress.playTime;s.healing=GameData.Progress.totalHeal;
            s.runTelemetry=new int[]{ticks,risk,forecasts,placement,timing,dodgeButtons,combatRequests,st,noncombat,changes,deflection,moved,sameSite,stallPeak,attack};
            s.traveledX=totalX;s.traveledY=totalY;
        }
    }
    public sealed partial class State {
        public string variant;
        public int treatmentFlags,playSeconds,healing;
        public int[] runTelemetry;
        public float traveledX,traveledY;
    }
}
