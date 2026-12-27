using System;
using System.Linq;
using System.Collections.Generic;
namespace SkulGym {
    internal static partial class Pilot {
        static Dictionary<int,int> attempts=new Dictionary<int,int>(),skip=new Dictionary<int,int>();
        static readonly PursuitCosts travelEvidence=new PursuitCosts();
        static readonly TripBudget travelPrice=new TripBudget();
        static bool Priced(State s,Bid b){
            // Only an optional, free offer with a measured health payoff
            // can be compared to the cost in health units.
            return b!=null&&b.restoration>0&&b.price==0&&s.cleared&&s.enemyCount==0;
        }
        static bool PriceDetour(State s,int index,Bid b){
            if(!Priced(s,b))return false;
            float x=X(s,index),y=Y(s,index);
            float width=Math.Max(.35f,s.halfWidth*2),reach=Math.Max(width,s.bodyHeight);
            float extra=float.PositiveInfinity;
            for(int j=0;j<s.objectCount;j++)if(ExitOnMap(s,j)){
                float path=TripBudget.Detour(s.footX,s.footY,x,y,X(s,j),Y(s,j),reach);
                extra=Math.Min(extra,path);
            }
            if(float.IsInfinity(extra))return false;
            float distance=TripBudget.Distance(s.footX,s.footY,x,y);
            float benefit=Math.Min(b.restoration,Math.Max(0,s.maxHp-s.hp));
            float speed=nav.WalkingStep();
            var quote=travelPrice.Price(s.objectIds[index],x,y,distance,width,extra,speed,benefit,Popup(s,index));
            Walk.Paths.Price(s,quote,s.objectIds[index],x,y,speed,travelPrice.Rate,Popup(s,index));
            return quote.defer;
        }
        static int rolls,waitLoot,seenGate=-1,uiStart,selectedSlot,toward,startedToward;
        static readonly Dictionary<int,int> focusFailures=new Dictionary<int,int>();
        static float bestTravel;
        static int previousTravel=-999;
        static string popup="";static bool fireUsed;
        static int altarFrame=-5000,altarRoom=-1;
        static int optionalGateRoom=-1,optionalGateAt=-1;
        static readonly bool extraChapter=Environment.GetEnvironmentVariable("PILOT_ENDING")=="emperor";
        static void NewMarket(){NewReplica();travelEvidence.Begin();contact.Clear();obstacle=0;inspectId=0;lockedSince=contactSince=-1;fireUsed=false;ClearShop();NewShelf();focusFailures.Clear();attempts.Clear();skip.Clear();waitLoot=rolls=toward=startedToward=0;popup="";uiStart=t;seenGate=-1;selectedSlot=-1;}
        static string Starter(State s){
            if(style=="alchemy")return "Alchemist";
            if(style=="pike")return "Skeleton_Spear";
            if(style=="shield")return "Skeleton_Shield";
            if(style=="ice")return "GlacialSkull";
            if(style=="wolf")return "werewolf";
            return "Ghoul";
        }
        static int ConsiderSwitch(State s,bool near,float gap,bool danger){
            if(!s.swapReady||t-lastSwap<34||gap>6||String.IsNullOrEmpty(s.nextSkull))return 0;
            if(HoldResources(s) || Has(s.skull,"Ghoul") && s.rank!="Rare" && s.hp>s.maxHp*.2f)return 0;
            if(Has(s.nextSkull,"Alchemist") && gap>1.2f)return Swap;
            if(Has(s.skull,"Alchemist")&&gap>1.65f && !danger)return 0;
            if(Has(s.skull,"Ghoul") && !Has(s.nextSkull,"Skul") && (near||danger)&&s.shield<1&&!s.skill1Ready)return Swap;
            if(Has(s.skull,"Ghoul") && Any(s.nextSkull,"Shield Glacial") && near && s.shield<1 && !s.skill1Ready)return Swap;
            if(Has(s.nextSkull,"Ghoul")||s.skull=="Skul"&&s.nextSkull!="Skul")return Swap;
            if((danger&&!s.dashReady||near&&!s.skill1Ready&&!s.skill2Ready && s.shield<1) && !Has(s.skull,"Ghoul"))return Swap;
            return 0;
        }
        static int Menu(State s){
            string nm=s.dialogueName??"";
            if(s.menuIndex>=0&&Has(s.focusName,"ItemSelectPopup"))nm="ItemSelect";
            if(nm!=popup){uiStart=t;popup=nm;}
            if(Has(nm,"ItemSelect")&&s.menuIndex>=0)return Replacement(s);
            if(Has(nm,"Upgrade")||Has(nm,"Panel/") && s.quartz>0 && Has(s.focusName,"Upgrade")){fireUsed=true;return PowerMenu(s);}
            if(Has(nm,"Inventory"))return Pulse(Cancel,12);
            if(altarRoom==s.room&&t>=altarFrame&&Chapter(s)==5){
                if(Has(nm,"Select")||Has(nm,"Confirm")||Has(nm,"Choice")){
                    if(t-uiStart<74)return 0;
                }
                return Pulse(OK,12);
            }
            if(t-uiStart>240 && (t-uiStart)%90<25)return Pulse(Cancel,10);
            return Pulse(OK,9);
        }
        static int Collect(State s){
            if(t<waitLoot){Why="wait reward";return 0;}
            if(collection.Pending(s.frame,s.room,s.gold,s.combat)){
                Why="collect dismantled coins";refreshed=-100;return 0;
            }
            if(t-previousTravel>5){toward=0;moveStale=0;}
            previousTravel=t;
            CopyReadback(s);PriceChoices(s);
            if(copyJob!=null&&copyJob.depth>0&&t-copyJob.changed<135&&!offers.Values.Any(x=>x.value>=800)){
                Why="wait displaced equipment";return 0;
            }
            Bid bid=null;int target=-1;float best=-9999;
            bool open=false;float exitDistance=1e5f;bool trader=false;
            string action="";bool dismantle=false;
            for(int i=0;i<s.objectCount;i++){

                if(s.objectNames[i].StartsWith("CollectorReroll/"))trader=true;
                if(Usable(s,i)>0 && ExitOnMap(s,i)){
                    open=true;exitDistance=Math.Min(exitDistance,Math.Abs(X(s,i)-s.footX)+Math.Abs(Y(s,i)-s.footY));
                }
            }
            if(open&&seenGate<0)seenGate=t;
            for(int i=0;i<s.objectCount;i++){
                if(Usable(s,i)==0)continue;
                string nm=s.objectNames[i],kind=nm.Split('/')[0],stock=s.stock[i];
                int id=s.objectIds[i],price=s.prices[i],n;
                bool falls=kind=="TreasureChest"||kind=="DroppedGear"||kind=="DroppedPotion"||kind=="PurchasablePotion";
                if(falls&&!Popup(s,i)&&!nav.SupportsDrop(X(s,i),Y(s,i),s))continue;
                if(skip.TryGetValue(id,out n)&&n>t)continue;
                float v=-20000;string tag=kind;bool destroy=false;
                float dx=X(s,i)-s.footX,dy=Y(s,i)-s.footY;
                float dist=Math.Abs(dx)+1.5f*Math.Abs(dy);
                if(s.objects[6*i+5]==0 && !trader && travelEvidence.Defer(id,X(s,i),Y(s,i),
                    Math.Abs(dx)+1.35f*Math.Abs(dy),Popup(s,i)))continue;
                Bid propose;
                if(offers.TryGetValue(id,out propose)){
                    if(propose.value<0)continue;
                    if(!trader&&PriceDetour(s,i,propose))continue;
                    if(s.objects[6*i+5]!=0&&open&&t-seenGate<48)continue;
                    v=propose.value;tag=propose.action;destroy=propose.discard;
                    if(tag.StartsWith("service ") && attempts.TryGetValue(id,out n)&&n>=1)continue;
                }
                else if(kind=="InteractionInvoker" && Has(nm,"/Gate/") && s.cleared){v=28;tag="route transition";}
                else if(kind=="InteractionInvoker" && Has(nm,"Watch Fire") && s.quartz>0 && !fireUsed){
                    v=218;tag="ability shop";
                }
                else if(kind=="InteractionInvoker" && Has(nm,"/Portalto") && s.difficulty>=0 && Chapter(s)==5 && s.cleared && s.bossKills>0 && s.clearedLevel>=s.difficulty){
                    bool extend=Has(nm,"/PortaltoChapter6/");
                    if(extend!=extraChapter){
                        if(optionalGateRoom!=s.room){optionalGateRoom=s.room;optionalGateAt=t;}
                        if(extend||t-optionalGateAt<300)continue;
                        bool farther=false;
                        for(int z=0;z<s.objectCount;z++)if(Usable(s,z)>0&&Has(s.objectNames[z],"/PortaltoChapter6/"))farther=true;
                        if(farther)continue;
                    }
                    v=360;tag=extend?"continue run":"return from mirror";
                }
                else if(kind=="InteractionInvoker" && Has(nm,"/DimensionAltar/") && s.difficulty>=0 && Chapter(s)==5 && s.cleared && s.bossKills>0){
                    v=325;tag="altar";
                }
                else if(kind=="InteractionInvoker" && nm.EndsWith("/Ghost")){
                    v=39;tag="story";
                }
                else if(kind=="InteractionInvoker" && (Has(nm,"Next Map") || Has(nm,"Story") || Has(nm,"NextMap") || Has(nm,"Ending")) && !Has(nm,"DLC")){
                    v=Popup(s,i)?36:4;tag="story";
                }
                else if((Has(nm,"Upgrade") ||Has(nm,"DarkAbility"))&&s.quartz>0){v=201;tag="ability shop";}
                else if(kind=="BossChest"||kind=="HardmodeChest"||kind=="TreasureChest"||kind=="Chest"||kind=="Grave"||kind=="DeterminedGrave"||kind=="DroppedRandomInscriptionItemBox"){
                    v=300;
                }
                else if(Has(nm,"Arachne")&&s.skull!="Skul"&&s.bones>=10 && s.rank!="Legendary"){
                    v=192;tag="awaken";
                }
                else if(Has(nm,"DroppedPotion")||Has(nm,"Potion")||Has(nm,"DroppedDark")||Has(nm,"AdventurerReward")||Has(nm,"AdventurerGearReward")||Has(nm,"GoldReward"))v=197;
                if(v<=-9999)continue;
                if(attempts.TryGetValue(id,out n)&&n>=(v<50?8:kind=="AdventurerGearReward"?8:4)){
                    if(!open&&n<10&&t-lastUse>230){skip[id]=t+220;}else continue;
                }
                float utility=v-Math.Min(4,.09f*dist);
                if(open&&!trader&&(kind=="DroppedGear" || tag.StartsWith("service "))){
                    float after=1e5f;
                    for(int j=0;j<s.objectCount;j++)if(Usable(s,j)>0&&ExitOnMap(s,j))
                        after=Math.Min(after,Math.Abs(X(s,j)-X(s,i))+Math.Abs(Y(s,j)-Y(s,i)));
                    float path=nav.ApproachDetour(s,X(s,i),Y(s,i));
                    float detour=Math.Max(0,dist+path+after-exitDistance-6);
                    // A distant optional pickup may require an entire round trip through hazards.
                    float travel=detour*(1.75f+.75f*(1-s.hp/Math.Max(1,s.maxHp)));
                    utility-=travel;
                    if(propose!=null)propose.travel=travel;
                }
                if(utility>best){best=utility;target=i;bid=propose;action=tag;dismantle=destroy;}
            }
            if(target<0){
                toward=0;moveStale=0;
                Why="search";
                if(open&&t-seenGate<45)return 0;
                if(!open && t-birth>180){
                    if(s.cleared||s.enemyCount==0){int visit=SeekExit(s);if(visit>=0)return visit;}
                    // A nearby free interaction may be what reveals the next
                    // part of the map. Check it before pressing on a sealed edge.
                    int investigate=Inspect(s);if(investigate>=0)return investigate;
                    int frontier=ApproachBoundary(s);if(frontier>=0)return frontier;
                    int survey=TraverseUnknown(s);if(survey>=0)return survey;
                }
                float x=s.bounds!=null&&s.bounds.Length==4?s.bounds[2]-1:s.footX+2;
                if((t-birth)%430>345)x=s.footX-3;
                if(s.objectCount>0){
                    for(int i=0;i<s.objectCount;i++)if(ExitOnMap(s,i) && !open && t-birth>230){
                        int way=nav.Go(s,X(s,i),Y(s,i));Why="explore "+nav.note;return way;
                    }
                }
                return nav.Go(s,x,s.footY);
            }
            if(WithholdDeparture(s,action,s.objects[target*6+5]!=0||s.objectNames[target].StartsWith("BossGate/")||s.objectNames[target].StartsWith("Elevator/")))return 0;
            float tx=X(s,target),ty=Y(s,target);
            int selected=s.objectIds[target];
            if(bid!=null)LogChoice(s,action,false);
            if(bid!=null&&bid.kind=="BossGate" && Math.Abs(tx-s.footX)<1.7f){
                for(int j=0;j<s.objectCount;j++)if(Usable(s,j)>0 && Popup(s,j)&&Has(s.objectNames[j],"InteractionInvoker")&&!Has(s.objectNames[j],"DLC")){
                    Why="confirm story";int k=DoUse();if(k!=0){portalRoom=s.room;portalUntil=t+920;}return k;
                }
            }
            if(bid!=null && bid.switchFirst && Math.Abs(tx-s.footX)<1.8f){
                Why="prepare replace "+s.nextSkull;
                if(!s.swapReady || (priorKey&Swap)!=0)return 0;
                refreshed=-100;waitLoot=t+45;
                return Swap;
            }
            float distance=Math.Abs(tx-s.footX)+1.35f*Math.Abs(ty-s.footY);
            if(selected!=toward||distance<bestTravel-.85f){
                toward=selected;startedToward=t;bestTravel=distance;moveStale=0;
            }
            bool exit=s.objects[target*6+5]!=0||action=="story";
            // The interaction list can contain overlapping prompts. A repeated focus on
            // another object's purchase button is evidence that a free item is occluded.
            if(!exit && s.interacting!=0 && s.interacting!=selected && !Popup(s,target) && distance<1.18f){
                int attemptsAt;focusFailures.TryGetValue(selected,out attemptsAt);
                focusFailures[selected]=++attemptsAt;
                if(attemptsAt>34 && open){
                    int j=Array.IndexOf(s.objectIds,s.interacting);
                    if(j>=0 && Math.Abs(tx-X(s,j))<.06f && Math.Abs(ty-Y(s,j))<.14f || attemptsAt>110){
                        if(bid!=null){bid.reason="another prompt has focus";LogChoice(s,"defer "+action,false);}
                        skip[selected]=t+3000;toward=0;moveStale=0;nav.Forget();Why="avoid wrong purchase";return 0;
                    }
                }
            }
            int patience=exit?2100:action=="food"||action.StartsWith("glyph")?1450:best<50?370:780;
            // Destructible scenery can still populate the enemy list after a wave.
            // An open gate in a cleared non-combat room certifies that leaving is feasible.
            if(!exit && !trader && s.cleared && !Popup(s,target) && (s.enemyCount==0 || open && !s.combat))
                travelEvidence.Spend(selected,tx,ty,distance,t,patience);
            if(t-startedToward>patience){
                skip[selected]=t+(exit?280:open?1600:360);toward=0;startedToward=t;nav.Forget();Why="reconsider inaccessible option";return 0;
            }
            bool localEstimate=action=="food"&&s.interacting==0&&s.grounded&&Math.Abs(tx-s.footX)<.57f&&Math.Abs(ty-s.footY-1)<.7f;
            bool immediate=s.interactionModes!=null&&target<s.interactionModes.Length&&s.interactionModes[target]=="Normal";
            if(OfferContact.Within(selected,s.interacting,s.objects[target*6+4]!=0,immediate,dismantle,
                s.grounded,tx-s.footX,ty-s.footY,localEstimate)){
                if(bid!=null && bid.kind=="InscriptionSynthesisEquipmentSlot")return Glyph(s,target,bid);
                Why="use "+action;
                int key=DoUse();
                if(key!=0){
                    if(action=="altar"){altarFrame=t;altarRoom=s.room;}
                    if(action=="story"||s.objectNames[target].StartsWith("BossGate/")||s.objectNames[target].StartsWith("Elevator/")){
                        portalRoom=s.room;portalUntil=t+920;
                    }
                    if(bid!=null){
                        if(dismantle && bid.price==0 && bid.offer!=null && bid.offer.StartsWith("Item|") && s.discardQuote!=null)
                            collection.Begin(s.frame,s.room,s.gold,s.discardQuote[target]);
                        RecordReturn(s,bid);TrackCopy(s,bid);
                        selectedSlot=bid.replace;
                        LogChoice(s,action,true);
                        if(bid.kind=="CollectorReroll"){rolls++;skip[selected]=t+110;}
                    }else LogChoice(s,action,true);
                    refreshed=-200;
                    int count;attempts.TryGetValue(selected,out count);attempts[selected]=count+1;
                    if(action=="continue run"||action=="return from mirror")waitLoot=t+940;
                    else if(action=="altar")waitLoot=t+305;
                    else if(dismantle){heldUse=t+75;waitLoot=heldUse+7;}
                    else if(!s.objectNames[target].StartsWith("DroppedGear/")&&s.interactionModes[target]=="Pressing"){
                        heldUse=t+78;waitLoot=heldUse+35;
                    }
                    else if(action=="Chest"||action=="TreasureChest"||action=="HardmodeChest"||action=="Grave"||action=="BossChest"||action=="DeterminedGrave")waitLoot=t+100;
                    else waitLoot=t+(action=="refresh"?97:action=="food"?110:30);
                }
                return key;
            }
            if(action.StartsWith("service ")&&s.interactionModes[target]=="Pressing"&&s.interacting==0&&s.grounded&&Math.Abs(tx-s.footX)<1.45f&&Math.Abs(ty-s.footY)<1.5f){
                Why="open rescue cage";int face=Dir(tx-s.footX,.11f);
                if(face!=0 && face!=(s.facing>0?R:L))return face;
                return Pulse(Attack,6);
            }
            if(Has(s.map,"BlackMarket")&&action.StartsWith("Item ")&&s.currency[target]=="Gold" && s.footY>ty+1.12f && s.grounded){
                Why="descend "+action;return (priorKey&Jump)==0?Jump|Down:Down;
            }
            if(s.objects[target*6+5]!=0){
                int clear=ClearPassage(s,tx);if(clear>=0)return clear;
            }
            if(!trader&&Priced(s,bid))
                travelPrice.Attempt(selected,tx,ty,TripBudget.Distance(s.footX,s.footY,tx,ty),Math.Max(.35f,s.halfWidth*2));
            int mv=nav.Go(s,tx,ty,true);
            Why=action+" "+nav.note;
            if(Math.Abs(tx-s.footX)<.13f && Math.Abs(ty-s.footY)<1.9f && !Popup(s,target)){
                if(moveStale>15 && s.grounded)mv=moveStale<40?R:L;
                if(++moveStale>=75){skip[selected]=t+520;moveStale=0;toward=0;}
                if(ty-s.footY>1.2f&&s.grounded&&t%18==0)mv=Jump;
            }else moveStale=0;
            return mv;
        }
    }
}
