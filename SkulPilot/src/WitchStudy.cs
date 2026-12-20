using System;
using System.Linq;
using System.Collections.Generic;
using Characters;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;
using HarmonyLib;
namespace SkulGym {
    public sealed partial class State {
        public int plannedTalent=-1,witchCost,witchOffered=-1;
    }
    internal static partial class Pilot {
        static readonly System.Reflection.FieldInfo witchWidget=AccessTools.Field(typeof(UI.Witch.TreeElement),"_bonus");
        static readonly System.Reflection.FieldInfo witchButton=AccessTools.Field(typeof(UI.Witch.TreeElement),"_button");
        static int[] lessons;
        static bool finishedStudies;
        static int startWitch=-1,lastWitch=-60,witchDue=-1,witchBudget,lastQuote,oldLevel;
        static int[] wishes;
        static int lastVisit=-1,studyTicks;
        static void LearnPlan(){
            finishedStudies=false;startWitch=witchDue=lastVisit=-1;lastWitch=-60;lessons=wishes=null;
            if(!NativeSlot.Enabled)return;
            string text=Environment.GetEnvironmentVariable("PILOT_WITCH_TARGET");
            if(String.IsNullOrEmpty(text))return;
            int[] desired=Array.ConvertAll(text.Split(','),Int32.Parse);
            var caps=Setup.Limits();
            if(desired.Length!=12||desired.Where((v,i)=>v<0||v>caps[i]).Any())throw new ArgumentException("Invalid talent ceilings");
            lessons=desired;
            wishes=Enumerable.Range(0,12).ToArray();
        }
        static int Study(State s){
            if(lessons==null||finishedStudies||s.chapter!="Castle")return -1;
            bool needed=false;
            for(int i=0;i<12;i++)if(s.traits[i]<lessons[i])needed=true;
            if(lastVisit!=s.room){startWitch=t;lastVisit=s.room;studyTicks=0;}
            if(studyTicks>3800){Why="mastery plan timed out";End=true;return 0;}
            if(witchDue>=0){
                if(s.traits[witchDue]==oldLevel+1 && s.darkQuartz==witchBudget-lastQuote){
                    s.policyAction=Why="paid talent "+witchDue+" cost "+lastQuote;
                    witchDue=-1;lastWitch=t;return 0;
                }
                if(t-lastWitch<30){Why="confirm talent";return 0;}
                if(s.traits[witchDue]!=oldLevel||s.darkQuartz!=witchBudget){End=true;Why="unmatched talent payment";return 0;}
                witchDue=-1;
            }
            if(!needed&&lastWitch<0){finishedStudies=true;return -1;}
            if(t-lastWitch<12){Why="await focus";return 0;}
            if(s.dialogue||s.blocked){
                var panel=UnityEngine.Object.FindObjectOfType<UI.Witch.Panel>();
                if(panel==null||!panel.isActiveAndEnabled){
                    if(!needed){Why="leave witch";return Pulse(Cancel,13);}
                    return -1;
                }
                studyTicks++;Why="review mastery";
                if(!needed){lastWitch=t;return Cancel;}
                var events=EventSystem.current;
                var focus=events==null?null:events.currentSelectedGameObject;
                var from=focus==null?null:focus.GetComponent<Selectable>();
                if(from==null){lastWitch=t;return Down;}
                var applied=Setup.Applied();
                var map=new Dictionary<int,Selectable>();
                foreach(var widget in UnityEngine.Object.FindObjectsOfType<UI.Witch.TreeElement>()){
                    if(!widget.isActiveAndEnabled)continue;
                    var bonus=witchWidget.GetValue(widget) as WitchBonus.Bonus;
                    var button=witchButton.GetValue(widget) as Selectable;
                    int index=Array.IndexOf(applied,bonus);
                    if(index<0 || button==null)continue;
                    if(button==from)s.witchOffered=index;
                    if(button.IsInteractable() && bonus.ready && bonus.level<Math.Min(bonus.maxLevel,lessons[index]) &&
                        bonus.levelUpCost>=0 && bonus.levelUpCost<=s.darkQuartz)map[index]=button;
                }
                if(map.Count==0){Why="no eligible talent";lastWitch=t;return Cancel;}
                int chosen=map.ContainsKey(s.witchOffered)?s.witchOffered:
                    wishes.Where(i=>map.ContainsKey(i)).OrderBy(i=>(map[i].transform.position-from.transform.position).sqrMagnitude).First();
                int move=DirectionTo(from,map[chosen]);
                s.plannedTalent=chosen;s.witchCost=applied[chosen].levelUpCost;
                Why="select talent "+chosen+" at "+s.witchOffered;
                if(move==OK){
                    if(s.witchOffered!=chosen||s.traits[chosen]>=lessons[chosen])return 0;
                    witchDue=chosen;witchBudget=s.darkQuartz;oldLevel=s.traits[chosen];lastQuote=s.witchCost;
                    s.policyAction=Why="request talent "+chosen+" quoted "+lastQuote;
                }
                lastWitch=t;return move;
            }
            if(!needed){finishedStudies=true;return -1;}
            for(int i=0;i<s.objectCount;i++){
                if(Usable(s,i)==0 || !(s.objectNames[i].StartsWith("Witch/") ||
                    s.castleRoles!=null&&s.castleRoles[i]=="Witch"&&s.objectNames[i].StartsWith("InteractionInvoker/")))continue;
                studyTicks++;
                if(Popup(s,i)){Why="visit witch";int b=DoUse();if(b!=0)lastWitch=t;return b;}
                float dx=X(s,i)-s.footX,dy=Y(s,i)-s.footY;Why="approach witch";
                if(Math.Abs(dy)>2.2f)return nav.Go(s,X(s,i),Y(s,i),true);
                return Dir(dx,.08f);
            }
            if(t-startWitch<60)return 0;
            return -1;
        }
    }
}
