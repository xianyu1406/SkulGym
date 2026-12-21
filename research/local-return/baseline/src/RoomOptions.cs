using System;
using System.Collections.Generic;
using System.Globalization;
namespace SkulGym {
    public sealed partial class State {
        public bool claimableReward;
        public int pendingDrops,optionalEngagements,fieldUses,rewardWaits,skippedPursuits;
        public string fieldGoal;
        public float fieldGain,fieldCostEstimate;
    }
    internal static partial class Pilot {
        // Observe actual changes in pickup eligibility. A live drop can appear
        // before landing. Waiting only after the reward pop-up used to miss it.
        sealed class Maturity {
            sealed class Seen {public int birth;public bool active;}
            readonly Dictionary<int,Seen> recent=new Dictionary<int,Seen>();
            int room=-1; float mean=43,spread=24,weight=0;
            internal int waits,uses,optional,ignored;
            internal void Observe(State s){
                if(s.frame==0){mean=43;spread=24;weight=0;waits=uses=optional=ignored=0;}
                if(room!=s.room||s.frame==0){room=s.room;recent.Clear();}
                s.pendingDrops=0;
                for(int i=0;i<s.objectCount;i++){
                    var kind=s.objectNames[i];
                    bool life=kind.StartsWith("Potion/")||kind.StartsWith("DroppedPotion/")||kind.StartsWith("PurchasablePotion/");
                    if(!life&&!kind.StartsWith("DroppedGear/")&&!kind.StartsWith("DroppedRandomInscriptionItemBox/"))continue;
                    int id=s.objectIds[i];Seen item;
                    if(!recent.TryGetValue(id,out item))recent[id]=item=new Seen{birth=s.frame};
                    if(item.active)continue;
                    int age=s.frame-item.birth;
                    if(Usable(s,i)>0){
                        item.active=true;
                        if(age>0&&age<=180){
                            float alpha=1f/Math.Min(20,++weight+4);
                            spread+=alpha*(Math.Abs(age-mean)-spread);mean+=alpha*(age-mean);
                        }
                        continue;
                    }
                    if(s.objects[6*i+2]==0||s.prices[i]>0||life&&s.hp>=s.maxHp||age>=Math.Max(55,Math.Min(200,mean+3.5f*spread)))continue;
                    if(s.bounds!=null&&s.bounds.Length==4&&(X(s,i)<s.bounds[0]-1||X(s,i)>s.bounds[2]+1||Y(s,i)<s.bounds[1]-2))continue;
                    s.pendingDrops++;
                }
                s.optionalEngagements=optional;s.fieldUses=uses;s.rewardWaits=waits;s.skippedPursuits=ignored;
            }
        }
        static readonly Maturity pickupTime=new Maturity();
        static bool WithholdDeparture(State s,string action,bool exit){
            if(s.pendingDrops<=0)return false;
            if(!exit&&action!="story"&&action!="altar"&&action!="continue run"&&action!="return from mirror")return false;
            Why="observe landing offers";pickupTime.waits++;return true;
        }
        static int lastObjective=-1,lastRoomTarget=-1,startedObjective;
        static float objectiveLife;
        static void NewOptions(){lastObjective=lastRoomTarget=-1;startedObjective=0;}
        static bool Defeatable(State s,int i) {
            // Optional, exposed low-health opponents can yield gear even once
            // the main encounter is cleared. Limit pursuit by opportunity cost.
            int k=i*13;
            float x=BodyX(s,i),y=BodyY(s,i),dist=Math.Abs(x-s.footX)+Math.Abs(y-s.footY)*1.35f;
            float health=s.enemies[k+4],cap=Math.Max(1,s.enemies[k+5]);
            float recent=Math.Max(.3f,Math.Max(s.activeThroughput,s.otherThroughput));
            float time=dist/6f+Math.Min(8,health/(9+recent));
            float worth=Math.Max(0,1-health/cap)*(12+Math.Max(0,9-s.items.Length));
            int id=s.enemyIds[i];
            if(lastObjective==id && t-startedObjective>0)time+=(t-startedObjective)/40f;
            if(health>=cap*.46f||worth<=time+1)return false;
            if(lastObjective!=id||objectiveLife>health+.01f){
                if(lastObjective!=id)pickupTime.optional++;
                lastObjective=id;startedObjective=t;objectiveLife=health;
            }
            return true;
        }
        // Decide whether to divert for a usable resource during an encounter.
        // Resources that do not improve the current state have zero payoff.
        static int Divert(State s,int foe){
            if(foe<0||s.cleared||s.evasion||t<waitLoot||t-lastUse<18||s.blocked||s.dialogue)return -1;
            int selected=-1;float best=0,worth=0,price=0;string action="";
            float ratio=s.hp/Math.Max(1,s.maxHp),capacity=Math.Max(1,s.maxHp);
            float exposure=Math.Max(0,1-ratio);
            for(int i=0;i<s.objectCount;i++){
                if(Usable(s,i)==0||s.prices[i]!=0)continue;
                string name=s.objectNames[i];float benefit=0;string verb="";
                if(name.StartsWith("CleansingObject/") && s.curse>0){
                    verb="cleanse";benefit=2+Math.Min(48,s.curse*2.6f)*(1+.3f*exposure);
                }else if((name.StartsWith("Potion/")||name.StartsWith("PurchasablePotion/"))&&s.hp<capacity){
                    string[] row=(s.stock[i]??"").Split('|');int heal=0;
                    if(row.Length==2)Int32.TryParse(row[1],out heal);
                    float incoming=Math.Min(capacity-s.hp,heal>0?heal:.15f*capacity);
                    benefit=100*incoming/capacity*(.3f+exposure*2.1f);
                    if(s.recoverable>incoming)benefit*=.3f;
                    if(exposure<.23f)benefit*=.15f;
                    verb="heal";
                }
                if(benefit<=0)continue;
                int id=s.objectIds[i],n;
                if(attempts.TryGetValue(id,out n)&&n>=2||skip.TryGetValue(id,out n)&&t<n)continue;
                float dx=X(s,i)-s.footX,dy=Y(s,i)-s.footY;
                float dist=Math.Abs(dx)+1.6f*Math.Abs(dy);
                if(!Popup(s,i)&&dist>Math.Min(26,5+.65f*benefit))continue;
                if(!Popup(s,i)&&s.grounded)dist+=nav.ApproachDetour(s,X(s,i),Y(s,i));
                float risk=Math.Max(0,s.expectedStrike)*8+Math.Max(0,s.policyRisk)*12;
                float cost=Popup(s,i)?.1f:(.55f+.45f*ratio)*dist+risk;
                if(id==lastRoomTarget)benefit*=1.16f;
                float profit=benefit-cost;
                if(profit<=best)continue;
                best=profit;worth=benefit;price=cost;selected=i;action=verb;
            }
            if(selected<0)return -1;
            int key=s.objectIds[selected];
            if(lastRoomTarget!=key){lastRoomTarget=key;fieldSince=t;}
            s.fieldGoal=action;s.fieldGain=worth;s.fieldCostEstimate=price;
            if(t-fieldSince>Math.Min(330,55+9*worth)){
                skip[key]=t+185;lastRoomTarget=-1;return -1;
            }
            if(Popup(s,selected)){
                if(s.interacting!=0&&s.interacting!=key)return -1;
                int command=DoUse();if(command==0)return -1;
                int count;attempts.TryGetValue(key,out count);attempts[key]=count+1;
                s.policyAction=Why="field use "+action;pickupTime.uses++;
                LogChoice(s,Why,true);lastRoomTarget=-1;
                return command;
            }
            float source,delay;
            if(!s.invulnerability&&Danger(s,out source,out delay))return -1;
            int step=nav.Go(s,X(s,selected),Y(s,selected),true);
            if(step==0)return -1;
            Why="divert "+action+" "+nav.note;
            return step;
        }
        static int fieldSince;
        // An inscription can spawn its own treasure chest while the actual
        // encounter is still locked. Only the game's reward activation event
        // or a usable exit certifies that no further combat is required.
        static bool RewardVisible(State s){return s.claimableReward&&s.cleared;}

    }
}
