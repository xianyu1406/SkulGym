using System;
using System.Collections.Generic;
using UnityEngine;

namespace SkulGym {
    // The only output of the live controller is a chord of game buttons.
    internal static partial class Pilot {
        const int L=1,R=2,Up=4,Down=8,Jump=16,Dash=32,Attack=64,SkillA=128,SkillB=256,Swap=512,Ess=1024,Use=2048,OK=4096,Cancel=8192;
        static string style=Environment.GetEnvironmentVariable("PILOT_STYLE")??"auto";
        static Walk nav=new Walk();
        static int eatingUntil=-1,lastMeal=-500;
        static int portalRoom=-1,portalUntil;
        static int highWater,lastHealthEvent,roomClass;static float lowObjective;
        static int t,zone=-1,birth,idle,priorKey,lastUse=-100,heldUse,moveStale;
        static int castleLast,castleLock,castleSelected;
        static float lastOut;
        static string zoneName="",ch="";
        static int Usable(State s,int i){return s.objects[6*i+2]!=0 && s.objects[6*i+3]!=0?1:0;}
        static bool Popup(State s,int i){return s.interacting!=0?s.interacting==s.objectIds[i]:s.objects[6*i+4]!=0;}
        static float X(State s,int i){return s.x+s.objects[6*i];}
        static float Y(State s,int i){return s.y+s.objects[6*i+1];}
        static int Dir(float a,float r=.06f){return a>r?R:a< -r?L:0;}
        static bool Has(string s,string part){return !String.IsNullOrEmpty(s)&&s.IndexOf(part,StringComparison.OrdinalIgnoreCase)>=0;}
        static int Chapter(State s){int n=s.chapter==null?0:s.chapter.Length;return n>0&&char.IsDigit(s.chapter[n-1])?s.chapter[n-1]-48:0;}
        static int Pulse(int button,int delay){return t%delay==0&&((priorKey&button)==0)?button:0;}
        static readonly bool stopAfterDark=Environment.GetEnvironmentVariable("PILOT_DARK_ONLY")=="yes";
        static int PlanCore(State s){
            Encounter(s);ReadDevices(s);
            if(stopAfterDark && darkAt>=0 && s.difficulty>=0 && Chapter(s)==6 && s.hiddenSeen && s.hiddenDoor && s.hp>0 && s.hiddenClear>=s.difficulty){
                End=true;Why="dark objective confirmed";return 0;
            }
            t=s.frame;
            if(!String.IsNullOrEmpty(s.resultSource)){
                Why="confirm ending";return Pulse(OK,13);
            }
            if(!String.IsNullOrEmpty(s.sensorError))throw new InvalidOperationException(s.sensorError);
            if(t==0||zone!=s.room||zoneName!=s.map||ch!=s.chapter){
                zone=s.room;zoneName=s.map;ch=s.chapter;birth=idle=t;
                lastOut=s.damage;moveStale=0;lastUse=t-40;heldUse=0;
                castleLast=t-60;castleLock=castleSelected=0;skullWheel=new Rotation();itemWheel=new Rotation();
                NewFight();NewMarket();NewOptions();highWater=t;lastHealthEvent=t;roomClass=0;lowObjective=float.MaxValue;
                if(t==0){portalRoom=-1;portalUntil=0;priorKey=0;nav=new Walk();eatingUntil=-1;lastMeal=-500;grey=previousHeal=0;confirmedMeals=0;startedGrey=0;}
            }
            if(s.damage>lastOut+.1f){idle=t;lastOut=s.damage;}
            for(int j=0;j<s.enemyCount;j++){
                int type=(int)s.enemies[j*13+7];
                if(type==2||type==3){
                    roomClass=Math.Max(roomClass,type);
                    float health=s.enemies[j*13+4];
                    if(health<lowObjective-.01f){lowObjective=health;lastHealthEvent=t;}
                }
            }
            if(s.blocked||s.dialogue)highWater=t;
            bool finale=Chapter(s)>=5;
            int maxTime=roomClass==3||Has(s.map,"Boss")||finale?124000:roomClass==2?61000:42000;
            int quiet=finale?29500:roomClass==3?20900:14800;
            if(t-birth>maxTime || t-Math.Max(lastHealthEvent,idle)>quiet && t-highWater>Math.Min(quiet,3650)){
                End=true;Why="no progress";return 0;
            }
            if(s.frame<3||String.IsNullOrEmpty(s.map)||String.IsNullOrEmpty(s.skull)||!s.hasCollider||s.hp<=0){
                Why="loading";return Pulse(OK,11);
            }
            nav.Refresh(s);nav.PriceContact(s,s.hp,s.maxHp);SnapshotStats(s);pickupTime.Observe(s);
            if(portalRoom==s.room && t<portalUntil){
                if(s.blocked||s.dialogue||s.dt<=0){portalUntil=Math.Max(portalUntil,t+760);}
                Why="wait for transition";
                if(s.blocked||s.dialogue)return Pulse(OK,10);
                return 0;
            }
            int mastery=Study(s);if(mastery>=0)return mastery;
            if(s.dialogue||s.blocked||s.dt<=0){
                Why="dialog "+s.dialogueName;
                return Menu(s);
            }
            if(Has(s.chapter,"Castle") && (!NativeSlot.Enabled||Has(s.map,"DemonCastle"))){
                int selected=NavigateGoal(s);if(selected>=0)return selected;
                return CastlePlan(s);
            }
            if(s.transformed && !s.nativeJump && s.invulnerability){
                // Some defensive transformations replace the jump controls. Preserve a safe
                // take-off point and wait for normal movement before traversing a gap.
                nav.Forget();Why="hold safe position";
                if(s.grounded){
                    var ledge=nav.Here(s.footX,s.footY,.25f);
                    if(ledge!=null)return Dir(ledge.Clamp(s.footX,s.halfWidth+.24f)-s.footX,.12f);
                }else if(s.vy< -6f&&s.skill1Ready&&Has(s.skill1,"jump")&&t-lastJump>20){
                    lastJump=t;return SkillA;
                }
                return 0;
            }
            if(t<heldUse){Why="dismantle";return Use;}
            if(t<eatingUntil){Why="consume flesh";return Down;}
            int shrine=Mythology(s);if(shrine>=0)return shrine;
            int choice=ConcurrentObjectives.Unexamined;
            int extra=cluesPath.Step(s,ref choice);if(extra>=0)return extra;
            if(choice==ConcurrentObjectives.Unexamined)choice=Enemy(s);
            ArbitrationTrace.Choice(choice);
            if(choice<0){
                int free=ReleasePrompt(s);if(free>=0)return free;
                int obstruction=ClearBarrier(s);if(obstruction>=0)return obstruction;
            }
            if(choice<0&&s.rescueNearby!=0){
                int action=Liberate(s);if(action>=0)return action;
            }
            if(!s.invulnerability&&!s.evasion){
                int escapeSurface=nav.SafeLanding(s,choice>=0?BodyX(s,choice):s.footX);
                if(escapeSurface>=0){s.policyAction=Why="leave harmful surface";return escapeSurface;}
            }
            if(Components.Clock)rhythm.See(s);
            int leave=Components.Dodge&&Components.Clock?fields.Avoid(s):-1;if(leave>=0)return leave;
            if(Components.Dodge && Components.Clock && useEscape && roomClass>=2){
                int multiple=volley.Plan(s,choice);if(multiple>=0)return multiple;
            }
            int anticipate=Components.Dodge&&Components.Clock?FromHistory(s):-1;if(anticipate>=0)return anticipate;
            if(CanConvert(s)){
                lastMeal=t;eatingUntil=t+7;Why="recover "+s.recoverable.ToString("F0");return Down|Attack;
            }
            int relocate=Components.Dodge&&Components.Clock?recentHits.Exit(s,choice):-1;if(relocate>=0)return relocate;
            int visit=Divert(s,choice);if(visit>=0)return visit;
            if(choice>=0)return Gather(s,Fight(s,choice));
            if((!s.cleared||s.combat) && s.enemyCount>0 && roomClass>=2){
                // A vanished collision box is not proof of safety during a staged attack.
                int cover=Cover(s);if(cover>=0)return cover;
                float source,delay;
                if(Components.Dodge&&!s.evasion&&!s.invulnerability && s.dashReady && t-lastDodge>=10 && Danger(s,out source,out delay)){
                    lastDodge=t;Why="dodge while repositioning";return Dash|(source>0?R:L);
                }
                if(t-idle<75){Why="watch phase";return 0;}
            }
            return Collect(s);
        }
        // Learn actual body dimensions while playing. If repeated failed jumps
        // persist after clearing a room, the other body may have more clearance.
        static Dictionary<string,float> seenHeight=new Dictionary<string,float>();
        static int checkedFailures,previousZone;
        static int Clearance(State s,int buttons){
            if(s.frame==0)seenHeight.Clear();
            if(s.room!=previousZone||s.frame==0){checkedFailures=0;previousZone=s.room;}
            if(!s.grounded||s.blocked||s.dialogue||s.transformed||s.bodyHeight<.42f||String.IsNullOrEmpty(s.skull))return buttons;
            if(s.actionType!="Skill"&&s.actionType!="Swap")seenHeight[s.skull]=s.bodyHeight;
            if(!s.cleared||s.combat||t-idle<710||!s.swapReady||t-lastSwap<360||String.IsNullOrEmpty(s.nextSkull))return buttons;
            if((buttons&(Jump|L|R))==0||(buttons&~(Jump|L|R))!=0||nav.FailedFlights()-checkedFailures<2)return buttons;
            float other;
            if(seenHeight.TryGetValue(s.nextSkull,out other)&&other>s.bodyHeight-.06f)return buttons;
            checkedFailures=nav.FailedFlights();lastSwap=t;nav.Forget();
            Why="change for clearance";return Swap;
        }
        internal static int Plan(State s){
            ThreatTrace.Begin(s.frame);
            StageSignals.Begin(s.frame);
            Walk.JointStudy.StartTick(s);
            ArbitrationTrace.Frame();
            if(Walk.ReleaseStudy.Active)Walk.ReleaseStudy.Acknowledge(nav,s,priorKey);
            nav.ObserveMotion(s,priorKey);
            WatchHealth(s);ObservePressure(s);recovery.Observe(s);steering.Observe(s);timeline.Observe(s);skills.Watch(s);recentHits.See(s);
            int previousDodge=lastDodge;int key=StageSignals.At(0,PlanCore(s));
            if(!End)key=StageSignals.At(1,Clearance(s,key));
            if(!End&&Components.Dodge){
                if(Components.Clock){
                    int response=StageSignals.At(2,recovery.Pick(s,key));
                    int protection=StageSignals.At(3,timeline.Protect(s,response));
                    int retimed=StageSignals.At(4,timeline.Retime(s,protection,previousDodge));
                    key=StageSignals.At(5,steering.Resolve(s,retimed));
                }
                else key=StageSignals.At(6,steering.Instant(s,key));
            }
            if(!s.blocked&&!s.dialogue&&s.grounded&&(s.wallLeft||s.wallRight)&&(key&(L|R))!=0&&(key&~(L|R|Jump))==0&&s.enemyCount>0){
                int way=(key&R)!=0?1:-1;
                if(way==1?s.wallRight:s.wallLeft){
                    int alternative=ClearPassage(s,s.footX+3*way);
                    if(alternative>=0)key=alternative;
                }
            }
            StageSignals.At(7,key);
            int exit=StageSignals.At(8,FinishPassage(s,key));
            key=StageSignals.At(9,AuthorizeSpending(s,exit));
            if(!End){
                int before=ProbeContact(s,key);
                key=StageSignals.At(10,Walk.ReleaseStudy.Active?Walk.ReleaseStudy.Select(nav,s,before,false):before);
            }else if(Walk.ReleaseStudy.Active)key=Walk.ReleaseStudy.Select(nav,s,key,true);
            Components.Watch(s,key,lastDodge==t&&s.enemyCount>0&&!s.cleared);
            skills.Record(s,key);
            BoundaryStudy.Record(s,key);ArbitrationTrace.End(s,key);
            Walk.Paths.Observe(nav,s,key,Why);
            Walk.ActionOutcome.Frame(nav,s,key,priorKey,waitLoot,heldUse,Why,Performance.CountedTotal);
            Walk.JointStudy.Final(nav,s,priorKey,key);
            StageSignals.Finish(s.frame,s.room,key);
            ThreatTrace.Frame(s,key,previousDodge,lastDodge);
            priorKey=key;
            return key;
        }
        static float lastReal=-60;
        static int DoUse(){
            float now=Time.realtimeSinceStartup;
            Walk.ActionOutcome.Requested(t,lastUse,priorKey,now,lastReal);
            if(t-lastUse<15 || (priorKey&Use)!=0||now-lastReal<.209f)return 0;
            lastReal=now;lastUse=t;return Use;
        }
        static int CastlePlan(State s) {
            int skull=-1,item=-1;
            const float pickupRange=.65f;
            var nearby=new ApproachChoice();
            bool manufactured=Has(s.chapter,"Hardmode");
            if(!manufactured){
                int ally=Greeting(s);if(ally>=0)return ally;
            }
            for(int i=0;i<s.objectCount;i++){
                var n=s.objectNames[i];if(Usable(s,i)==0)continue;
                if(Has(n,"SkullManufacturingMachine"))skull=i;
                else if(Has(n,"ItemManufacturingMachine"))item=i;
                else if(Has(n,"DroppedGear")&&s.prices[i]==0&&!Has(s.stock[i],"Weapon|Skul|")){
                    float dx=X(s,i)-s.footX,dy=Y(s,i)-s.footY;
                    nearby.Offer(i,s.objectIds[i],Popup(s,i)&&Math.Abs(dx)<pickupRange,dx,dy);
                }
            }
            if(manufactured && Has(s.map,"DemonCastle") && t-birth<6450 && s.footY> -8){
                int gear=nearby.Index;
                if(gear>=0){
                    float a=X(s,gear)-s.footX,b=Y(s,gear)-s.footY;
                    Why="collect start "+s.stock[gear];
                    if(Has(s.stock[gear],"Weapon|") && s.skull!="Skul" && s.nextSkull=="Skul" && castleSelected>=2){
                        if(s.swapReady && (priorKey&Swap)==0)return Swap;
                        return 0;
                    }
                    if(Popup(s,gear)&&Math.Abs(a)<pickupRange)return DoUse();
                    if(Math.Abs(a)>.25f)return Dir(a);
                    if(b>.5f && (s.grounded || s.vy<1 && s.airJumpCount==0) && (priorKey&Jump)==0)return Jump;
                    if(b< -1.5f && s.grounded && (priorKey&Jump)==0)return Jump|Down;
                    return 0;
                }
                if(t<castleLock){Why="fabrication";return 0;}
                int j=-1;
                string want="";
                if(s.skull=="Skul"&&String.IsNullOrEmpty(s.nextSkull)&&Array.IndexOf(s.tech,"SkullManufacturingMachine")>=0){
                    j=skull;want=Starter(s);
                }else if(castleSelected==1 && s.skull!="Skul" && s.nextSkull=="Skul" && BuySecond(s,true) && skullWheel.next!="" && skullWheel.next!="Skul" && Array.IndexOf(s.tech,"SkullManufacturingMachine")>=0){
                    j=skull;want=skullWheel.next;
                }else if(Array.IndexOf(s.tech,"SuppliesManufacturingMachine")>=0&&(s.items.Length==0 || s.items.Length==1 && itemWheel.next!="" && BuySecond(s,false))){
                    j=item;want=s.items.Length==0?"supplies":itemWheel.next;
                }
                if(want!=""){
                    Why="choose "+want;
                    if(j<0)return 0;
                    float dx=X(s,j)-s.footX;
                    if(Math.Abs(dx)>.095f)return Dir(dx);
                    if(s.footY>Y(s,j)+.68f&&s.grounded)return (priorKey&Jump)==0?Jump|Down:0;
                    if(!Popup(s,j)){
                        if(s.grounded && (priorKey&Jump)==0 && t%45==0)return Jump;
                        if(t%120>88&&s.items.Length==0)return R;
                        return 0;
                    }
                    string seen=s.displayIcons[j];
                    if(String.IsNullOrEmpty(seen)){
                        if(t-castleLast>45){castleLast=t;castleLock=t+36;return DoUse();}
                        return Pulse(OK,10);
                    }
                    want=VisibleChoice(s,j==skull,seen);
                    Why=(want==""?"inspect rotation":"choose "+want)+" saw "+seen;
                    if(seen==want&&t-castleLast>=17){
                        int key=DoUse();if(key==0)return 0;
                        if(j==skull)castleSelected++;
                        castleLast=t;castleLock=t+115;return key;
                    }
                    if(seen!=want&&t-castleLast>=17){
                        castleLast=t;(j==skull?skullWheel:itemWheel).presses++;return Down;
                    }
                    return 0;
                }
            }
            int device=VisitDevice(s);if(device>=0)return device;
            Why="leave castle";
            return R|Pulse(OK,11);
        }
    }
}
