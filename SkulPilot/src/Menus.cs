using System;
using System.IO;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.EventSystems;
using UnityEngine.Events;
using UI.Upgrades;

namespace SkulGym {
    internal static partial class Pilot {
        static Dictionary<string,int> bought=new Dictionary<string,int>();
        static int lastPurchase,lastAttempt,menuWallet,missingFocus;
        static string pendingPower="";
        static bool IsMenu(Selectable b){
            return b!=null && b.IsActive() && b.IsInteractable();
        }
        static int DirectionTo(Selectable from,Selectable goal){
            if(from==null || goal==null)return 0;
            if(from==goal)return OK;
            var agenda=new Queue<Selectable>();
            var dir=new Dictionary<Selectable,int>();
            agenda.Enqueue(from);dir.Add(from,0);
            while(agenda.Count>0 && dir.Count<=260){
                var at=agenda.Dequeue();
                var next=new[]{at.FindSelectableOnLeft(),at.FindSelectableOnRight(),at.FindSelectableOnUp(),at.FindSelectableOnDown()};
                for(int j=0;j<4;j++){
                    var n=next[j];if(!IsMenu(n)||dir.ContainsKey(n))continue;
                    int k=dir[at]==0?(1<<j):dir[at];
                    if(n==goal)return k;
                    dir[n]=k;agenda.Enqueue(n);
                }
            }
            var d=goal.transform.position-from.transform.position;
            if(Math.Abs(d.x)>Math.Abs(d.y))return d.x>0?R:L;
            return d.y>0?Up:Down;
        }
        static float PowerScore(State s,string label,int lvl,int cost){
            bool gh=Has(s.skull,"Ghoul")||Has(s.nextSkull,"Ghoul");
            int tier=Chapter(s);
            float v=0;
            if(Any(label,"Piety 虔诚 信仰 祈祷"))v=gh?151:117;
            else if(Any(label,"RecklessPosture Reckless 无谋 鲁莽 轻率"))v=142;
            else if(Any(label,"CollectionDesire Collector Collection 收集欲 收藏欲"))v=133;
            else if(Any(label,"SuperBaby 超级婴儿 超级宝宝"))v=118;
            else if(Any(label,"KingSlayer 弑君 弑王 国王杀手"))v=tier>=3?118:95;
            else if(Any(label,"WeaknessExposure 弱点暴露 暴露弱点"))v=99;
            else if(Any(label,"AdamantiumSkeleton 金刚 金属骨架"))v=104;
            else if(Any(label,"GoGetter Go-Getter 猎物 进取"))v=72;
            else if(Any(label,"BoneShield 骨盾"))v=gh?4:55;
            else if(Any(label,"ThornsArmor 荆棘"))v=54;
            else if(Any(label,"Glutton 暴食"))v=87;
            else if(Any(label,"Whalebone 鲸骨"))v=64;
            else if(Any(label,"Life 精力 体力 生命 防御"))v=62;
            else if(Any(label,"RebornRecovery 复活 重新组装 复生"))v=s.revives>0?0:48;
            else if(Any(label,"ManyHitMark 连击"))v=55;
            else if(Any(label,"HandOfDestroyer ShortHand WarriorShort 短手 近距离"))v=70;
            if(v>0)v+=lvl*3-Math.Max(0,cost-2)*1.85f;
            return v;
        }
        static void ClearShop(){
            bought.Clear();pendingPower="";menuWallet=-1;
            lastPurchase=lastAttempt=t-50;missingFocus=0;
        }
        static int PowerMenu(State s){
            int dt=t-uiStart;
            if(dt<15 || t-lastAttempt<7)return 0;
            if(dt>750 || s.quartz<=0)return Pulse(Cancel,10);
            lastAttempt=t;
            if(menuWallet!=-1 && t-lastPurchase>=16){
                if(s.quartz>=menuWallet){
                    int k;bought.TryGetValue(pendingPower,out k);bought[pendingPower]=k+1;
                }
                menuWallet=-1;
            }
            var sys=EventSystem.current;
            GameObject focus=sys==null?null:sys.currentSelectedGameObject;
            var from=focus!=null?focus.GetComponent<Selectable>():null;
            if(from==null)return ++missingFocus>25?Cancel:Down;
            var menu=new List<Investment>();
            var labels=new List<string>();
            foreach(var e in UnityEngine.Object.FindObjectsOfType<UpgradedElement>()){
                if(e.isActiveAndEnabled)InspectPower(s,e.reference,e.selectable,menu,labels);
            }
            foreach(var e in UnityEngine.Object.FindObjectsOfType<UpgradeElement>()){
                if(e.isActiveAndEnabled)InspectPower(s,e.reference,e.selectable,menu,labels);
            }
            if(dt<26 && !String.IsNullOrEmpty(folder))File.AppendAllText(System.IO.Path.Combine(folder,"abilities.txt"),s.room+" "+String.Join(", ",labels.ToArray())+Environment.NewLine);
            Investment plan=ChoosePower(s,menu);
            if(plan==null)return Cancel;
            string choice=plan.ability.name;
            Selectable target=plan.button;
            int step=DirectionTo(from,target);
            Why="dark power "+choice;
            if(step==OK){
                if(t-lastPurchase<22)return 0;
                menuWallet=s.quartz;lastPurchase=t;pendingPower=choice;
                LogChoice(s,"dark power "+choice,true);
            }
            return step;
        }
    }
}
