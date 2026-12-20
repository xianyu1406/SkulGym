using System;
using Level.Npc;
using Data;
namespace SkulGym {
    public sealed partial class State {
        public int displayedMirror=-1,profileMirror=-1;
        public string nativePurpose;
        public string[] castleRoles;
    }
    internal static partial class Pilot {
        static int targetTier=-2,goalAt=-1,lastTierInput=-500,mirrorRequested=-1000,choiceTicks;
        // A castle NPC may initially expose a conversation before its normal services.
        // Resolve the owner of the current public prompt, without matching room IDs.
        internal static string CastleRole(InteractiveObject obj){
            if(!obj)return "";
            var p=obj.transform;
            while(p!=null&&p.parent!=null){
                if(p.parent.name=="NPCs")return p.name.Replace("(Clone)","").Trim();
                p=p.parent;
            }
            return "";
        }
        static int NavigateGoal(State s) {
            if(!NativeSlot.Enabled||s.chapter!="Castle")return -1;
            if(goalAt<0){
                goalAt=t;choiceTicks=0;
                var option=Environment.GetEnvironmentVariable("PILOT_DESTINATION");
                if(!Int32.TryParse(option,out targetTier))targetTier=-1;
            }
            if(targetTier<0)return -1;
            s.nativePurpose="mirror "+targetTier;
            if(targetTier>Math.Min(10,s.clearedLevel+1)||!GameData.Generic.normalEnding){
                Why="target not open";End=true;return 0;
            }
            if(++choiceTicks>6200){End=true;Why="castle plan blocked";return 0;}
            s.profileMirror=GameData.HardmodeProgress.hardmodeLevel;
            int guide=-1,portal=-1,discovery=-1;
            for(int k=0;k<s.objectCount;k++){
                if(s.objectNames[k].StartsWith("Dwarf/"))guide=k;
                else if(Usable(s,k)>0 && s.castleRoles!=null && s.castleRoles[k]=="Dwarf")discovery=k;
                if(s.objectNames[k].StartsWith("HardmodeMagicMirror/"))portal=k;
            }
            if(portal<0){
                int j=discovery>=0?discovery:guide;
                if(j<0){Why="find mirror";return 0;}
                Why="discover route from "+s.castleRoles[j];
                if(!Popup(s,j))return Dir(X(s,j)-s.footX,.08f);
                if(t-lastTierInput<72)return 0;
                int use=DoUse();if(use!=0)lastTierInput=t;
                return use;
            }
            var dwarf=UnityEngine.Object.FindObjectOfType<Dwarf>();
            if(dwarf!=null)s.displayedMirror=dwarf.tryLevel;
            bool ready=s.profileMirror==targetTier && (s.displayedMirror<0||s.displayedMirror==targetTier) && Usable(s,portal)>0;
            int chosen=ready?portal:guide;
            if(chosen<0){Why="look for difficulty selector";return 0;}
            float dx=X(s,chosen)-s.footX,dy=Y(s,chosen)-s.footY;
            if(!Popup(s,chosen)){
                Why=ready?"approach mirror":"approach selector";
                if(Math.Abs(dy)>2.1f)return nav.Go(s,X(s,chosen),Y(s,chosen),true);
                return Dir(dx,.06f);
            }
            if(!ready){
                Why="select mirror "+targetTier+" saw "+s.displayedMirror;
                if(t-lastTierInput<15)return 0;
                lastTierInput=t;
                if(s.displayedMirror<0)return 0;
                return s.displayedMirror>targetTier?Down:Up;
            }
            Why="enter mirror "+targetTier;
            if(t-mirrorRequested<150)return 0;
            int button=DoUse();
            if(button!=0)mirrorRequested=t;
            return button;
        }
    }
}
