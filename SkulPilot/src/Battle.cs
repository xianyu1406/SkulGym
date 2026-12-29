using System;
using System.Collections.Generic;
using UnityEngine;

namespace SkulGym {
    internal static partial class Pilot {
        static int riskCount,learnedActions;
        static int lastAim,hitAt,lastDodge,lastJump,lastCast,lastSwing,lastSwap,lastCall,banUntil,badId,lastTurn;
        static float prevLife;
        static void NewFight(){
            opponents.Start();risingActor=jumpCount=jumpBlocked=0;liftId=0;wakeAt=-500;lastAim=badId=0;hitAt=t;prevLife=-1;banUntil=0;
            lastDodge=lastJump=lastCast=lastSwing=lastSwap=lastCall=lastTurn=t-80;
        }
        static float EX(State s,int i){return s.x+s.enemies[13*i];}
        static float EY(State s,int i){return s.y+s.enemies[13*i+1];}
        static bool Broad(State s,int i){return s.hitboxes!=null && s.hitboxes.Length>i*4+3 && s.hitboxes[4*i+2]-s.hitboxes[4*i]>s.enemies[13*i+8]+.6f && s.hitboxes[4*i+3]-s.hitboxes[4*i+1]>.20f;}
        static float BodyX(State s,int i){
            if(Broad(s,i))return .5f*(s.hitboxes[i*4]+s.hitboxes[i*4+2]);
            return s.enemyBoxes[4*i+2]-s.enemyBoxes[i*4]>.08f?.5f*(s.enemyBoxes[4*i]+s.enemyBoxes[4*i+2]):EX(s,i);}
        static float BodyY(State s,int i){
            if(Broad(s,i))return s.hitboxes[4*i+1];
            return s.enemyBoxes[4*i+3]-s.enemyBoxes[i*4+1]>.08f?s.enemyBoxes[4*i+1]:EY(s,i);}
        static bool Danger(State s,out float source,out float urgency){
            float x=s.footX, y=s.footY, w=s.halfWidth,h=s.bodyHeight;
            float best=99;source=0;
            var v=s.triggers;
            if(v!=null)for(int i=0;i<v.Length;i+=6){
                int a=(int)v[i];float delay=v[i+1];
                if(delay< -1 || delay>(Components.Clock?7:0))continue;
                float left=v[i+2],bot=v[i+3],right=v[i+4],top=v[i+5];
                float expand=right-left<.09f?1.55f:.17f;
                float reach=top-bot<.1f?1.35f:.15f;
                if(left>x+w+expand || right<x-w-expand || top<y-reach||bot>y+h+reach)continue;
                if(!Footprint.Overlap(s.triggerAxes,i/6,x-.5f*(left+right),y+.5f*(h-bot-top),w+expand,h*.5f+reach))continue;
                if(delay<best){source=EX(s,a)-x;best=delay;}
            }
            v=s.sweeps;
            if(v!=null)for(int i=0;i<v.Length;i+=5){
                if(v[i]<=x+w+.12f && v[i+2]>=x-w-.12f && v[i+1]<=y+h+.16f && v[i+3]>=y-.16f &&
                    Footprint.Overlap(s.sweepAxes,i/5,x-.5f*(v[i]+v[i+2]),y+.5f*(h-v[i+1]-v[i+3]),w+.12f,h*.5f+.16f)){best=0;source=(v[i]+v[i+2])/2-x;}
            }
            v=s.projectiles;
            if(v!=null)for(int i=0;i<v.Length;i+=6){
                float ax=s.x+v[i]-x,ay=s.y+v[i+1]-y;
                if(Math.Abs(ax)>6||Math.Abs(ay)>6)continue;
                float r=Math.Max(.13f,Math.Min(v[i+4]*.75f,.97f));
                if(v[i+5]<=0&&Math.Abs(v[i+2])+Math.Abs(v[i+3])<.1f)continue;
                for(int k=0;k<=(Components.Clock?6:0)&&k<best;k++){
                    // Projectile.speed is world displacement per physics tick, not units/second.
                    float px=ax+v[i+2]*k-s.vx*k/60f,py=ay+v[i+3]*k-s.vy*k/60f;
                    if(Math.Abs(px)<=w+r+.06f&&py>=-r&&py<=h+r){best=k;source=ax;break;}
                }
            }
            urgency=best;
            if(!s.invulnerability&&!s.evasion&&best<6){return true;}
            return false;
        }
        static readonly BlockedRoute approach=new BlockedRoute();
        static int Enemy(State s){
            Walk.JointStudy.Reset(s);
            approach.Update(s.frame,s.room,s.kills,s.damage,s.footX,s.footY,s.halfWidth,s.wallLeft,s.wallRight,priorKey);
            opponents.Observe(s);if(Components.Clock){timing.See(s);Components.timing++;}int selected=-1;
            float best=float.MaxValue;
            bool open=false,rewarded=false,prize=RewardVisible(s);
            for(int j=0;j<s.objectCount;j++){
                if(Usable(s,j)>0 && ExitOnMap(s,j))open=true;
                if(s.cleared && (s.objectNames[j].StartsWith("AdventurerGearReward/")||s.objectNames[j].StartsWith("BossChest/")))rewarded=true;
            }
            for(int i=0;i<s.enemyCount;i++){
                int k=13*i;
                int type=(int)s.enemies[k+7];
                float hp=s.enemies[k+4];string name=s.enemyNames[i];
                if((s.enemies[k+8]<.025f && s.enemies[k+9]<.025f&&!Broad(s,i))||hp<.01f||type==5||type==7||name=="Unspecified" && s.enemies[k+5]<=1)continue;
                if((open||prize||s.cleared&&!s.combat)&&type!=3&&type!=2){pickupTime.ignored++;continue;}
                if(type==2 && s.cleared && (rewarded || open || t-idle>300 && !s.combat) && !Defeatable(s,i))continue;
                float ex=BodyX(s,i),ey=BodyY(s,i);
                float width=Broad(s,i)?s.hitboxes[4*i+2]-s.hitboxes[4*i]:s.enemies[k+8];
                float height=Broad(s,i)?s.hitboxes[4*i+3]-s.hitboxes[4*i+1]:s.enemies[k+9];
                if(Guarded(s,i)){
                    ex=WardX(s,i);ey=WardY(s,i);width=s.wardBoxes[4*i+2]-s.wardBoxes[4*i];height=s.wardBoxes[4*i+3]-ey;
                }
                float dx=Math.Max(0,Math.Abs(ex-s.footX)-.5f*width);
                float dy=Math.Max(0,Math.Max(ey-s.footY-s.bodyHeight*.6f,s.footY-ey-height));
                float cost=dx+dy*2.35f+Math.Min(1,hp/600f);
                if(s.enemies[k+12]!=0)cost+=7;
                if(Guarded(s,i))cost-=5.5f;
                if(Has(name,"Priest")||Has(name,"Wizard")||Has(name,"Healer"))cost-=1.9f;
                if(name=="Unspecified"&&type!=2)cost+=5;
                cost-=opponents.Bias(s,i);
                if(type==3)cost-=s.enemies[k+12]==0?Math.Min(27,6+s.enemies[k+5]/800):1.4f;
                if(badId==s.enemyIds[i] && t<banUntil)cost+=s.focusTarget==badId?13:90;
                var origin=nav.Here(s.footX,s.footY,.5f);
                var landing=nav.Target(ex,ey);
                if(origin!=null && landing!=null && origin==landing)cost-=6.8f;
                if(origin!=null && !origin.thin && dy>2.2f && ey<s.footY && origin.Gap(ex)<.1f)cost+=Math.Min(15,Math.Max(0,Math.Min(ex-origin.l,origin.r-ex)));
                if(s.enemyIds[i]==lastAim && t-hitAt<340 && (cost<24 || dx<9))cost-=Math.Min(10,2.5f+dx*.6f); if(type==4 && t-idle<280)cost+=1.4f;
                if(type<3 && !Guarded(s,i))cost+=approach.Cost(s.footX,ex);
                Walk.ActionOutcome.Candidate(s,i,lastAim,cost,dx,dy,origin,landing,ex,ey,hp);
                Walk.JointStudy.Candidate(s,i,cost,dx,dy,landing,ex,ey,width,height);
                if(cost<best){best=cost;selected=i;}
            }
            Walk.ActionOutcome.Selected(s,selected);
            if(Walk.JointStudy.Active)Walk.JointStudy.Propose(nav,s,selected,priorKey,1.16f*estimatedContact.Scale());
            selected=Walk.Nomination.Resolve(s.frame,selected);
            if(selected>=0){
                int id=s.enemyIds[selected];
                float hp=s.enemies[13*selected+4]+(s.enemyShields==null?0:s.enemyShields[selected]);
                if(lastAim!=id){lastAim=id;prevLife=hp;hitAt=t;}
                if(prevLife-hp>.01f)hitAt=t;
                prevLife=hp;
                if(t-hitAt>440 && !nav.SpringRoute(s)){
                    banUntil=t+175;badId=id;hitAt=t;nav.Forget();
                }
            }
            return selected;
        }
        static int Fight(State s,int i){
            return StageSignals.Fight(ComputeFight(s,i));
        }
        static int ComputeFight(State s,int i){
            Walk.ActionStudy.Fight(s,s.enemyIds[i]);
            int k=i*13;
            string name=s.enemyNames[i];
            float px=s.footX,py=s.footY;
            float ex=BodyX(s,i),ey=BodyY(s,i),w=s.enemies[k+8]*.5f,h=s.enemies[k+9];
            if(Broad(s,i)){w=(s.hitboxes[4*i+2]-s.hitboxes[4*i])*.5f;h=s.hitboxes[4*i+3]-s.hitboxes[4*i+1];}
            bool guarding=Guarded(s,i);
            if(guarding){
                ex=WardX(s,i);ey=WardY(s,i);w=(s.wardBoxes[4*i+2]-s.wardBoxes[4*i])*.5f;h=s.wardBoxes[4*i+3]-ey;
            }
            float dx=ex-px,dy=ey-py;
            float gap=Math.Max(0,Math.Abs(dx)-w);
            float vertical=Math.Max(0,Math.Max(dy,-dy-h));
            int dir=Dir(dx,.035f);
            bool boss=(int)s.enemies[k+7]==3,gh=Has(s.skull,"Ghoul"),power=s.category=="Power",baseSkul=s.skull=="Skul";
            float radius=gh?2.18f:power?1.88f:1.16f;
            bool near=gap<=radius && dy<s.bodyHeight+.45f && dy+h>-.65f;
            bool face=dir==0||dir==(s.facing>0?R:L);
            bool attacking=s.actionType=="BasicAttack"||s.actionType=="JumpAttack"||s.actionType=="Skill";
            float hp=s.enemies[k+4]+(s.enemyShields==null?0:s.enemyShields[i]);
            estimatedContact.Observe(t,s.room,s.enemyIds[i],s.skull,hp,dx,dy,s.halfWidth,
                !guarding&&hp>0&&s.enemies[k+12]==0,attacking,(priorKey&(Attack|SkillA|SkillB))!=0);
            bool trustworthy=!near||estimatedContact.Keep(gap,dy,s.bodyHeight,h,radius,face);
            if(!trustworthy)near=false;
            if(!guarding&&!boss){
                int extended=verticalRange.Move(s,i);if(extended>=0)return extended;
            }
            if(!guarding&&!boss && (int)s.enemies[k+7]!=2){
                int overhead=FromBelow(s,i,dx,dy);if(overhead>=0)return overhead;
                int step=TryStep(s,i,dx,dy);
                if(step>=0)return step;
            }
            if((nav.SpringRoute(s)||nav.InFlight(s)||nav.Crossing(s))&&!near || nav.ProtectLanding(s,ex,ey)){
                int way=nav.Go(s,ex,ey);Why="ride "+nav.note;return way;
            }
            float source,delay;
            bool danger=Danger(s,out source,out delay)&&Components.Dodge;
            bool shelter=s.hasEssence && Has(s.essence,"Slime");
            if(Components.Dodge&&shelter&&s.essenceCd<.001f&&!s.invulnerability&&!s.evasion&&!s.dashReady&&
                (danger||s.expectedStrike>.6f) && t-lastCall>25 && (s.shield<6||s.hp<s.maxHp*.4f)){
                lastCall=t;Why="protect with essence";return Ess;
            }
            int cover=Cover(s);if(cover>=0)return cover;
            if((Risk.model!=null||!Components.Neural) && !s.invulnerability && !s.evasion){
                float predicted=Risk.model==null?0:Hazard(s);riskCount++;
                if(Components.Dodge && useEscape && (!boss || name!="Yggdrasil") && s.orbSizes!=null && (s.projectileCount>0 || s.sweeps!=null || s.triggers.Length>0 || t-lastJump<21)){
                    float delayCost=Math.Min(8f,Math.Max(0,t-idle-160)/85f)*Math.Min(1,vertical/5f+Math.Max(0,gap-6)/6f);
                    float bearing=delayCost>0?nav.NextDirection(s,ex,ey):dx;
                    int safe=escapes.Pick(s,nav,bearing,predicted,delayCost);
                    if(safe>=0){
                        if((safe&Jump)!=0)lastJump=t;
                        if((safe&Dash)!=0)lastDodge=t;
                        Why="evade forecast";
                        if(s.predictedLoss>0)s.policyAction="trajectory defense";
                        return safe;
                    }
                }
                if(Components.Dodge&&predicted>=.085f && !danger && (gap<6||s.projectileCount>0) && vertical<4.5f){
                    s.leftRisk=Hazard(s,-1.75f);s.rightRisk=Hazard(s,1.75f);
                    int escape=s.leftRisk<s.rightRisk?L:R;
                    if(s.wallRight)escape=L;
                    if(s.wallLeft)escape=R;
                    if(Risk.enabled && s.dashReady && t-lastDodge>=18 && (s.shield<6||predicted>.185f) && (predicted>.17f || Math.Min(s.leftRisk,s.rightRisk)<predicted*.68f)){
                        learnedActions++;s.policyAction="risk dash";Why=s.policyAction;lastDodge=t;return escape|Dash;
                    }
                    if(Risk.enabled && !HoldResources(s) && !s.dashReady && s.swapReady && s.shield<6 && t-lastSwap>60 && predicted>.14f && s.recoverable<.5f){
                        learnedActions++;s.policyAction="risk swap";Why=s.policyAction;lastSwap=t;return Swap;
                    }
                }
            }
            if(guarding)return RemoveWard(s,i,dx,dy,w,h);
            if(name=="Yggdrasil")return Tree(s,i,dir,dx,dy,gap,danger,source);
            if(Components.Dodge&&name=="EntApocalypse"&&Has(s.enemyMotionClips[i],"Loop")&&gap<4.6f&&vertical<2.2f){
                if(s.dashReady&&!s.evasion&&t-lastDodge>18){
                    lastDodge=t;Why="pass rotating branches";return dir|Dash;
                }
                if(s.grounded&&!s.evasion && t-lastJump>30){lastJump=t;Why="avoid rotating branches";return Jump|dir;}
            }
            if(!boss && dy>4.72f && t-idle>75 && !(dy<5.75f && Math.Abs(dx)<8f && nav.Here(ex,ey,.56f)!=null && nav.Here(ex,ey,.56f).thin)){
                if(t-idle>420 && s.grounded && s.swapReady && gh && s.category=="Power" && s.rank=="Rare" && t-lastSwap>130){lastSwap=t;Why="mobility";return Swap;}
                Why="climb";
                int keys=nav.Go(s,ex,ey);Why+=" "+nav.note;return keys;
            }
            if(s.evasion && (t-lastDodge<13 || danger || s.actionType=="Dash")){
                Why="evade";return 0;
            }
            if(danger && s.dashReady && t-lastDodge>=9){
                int side=source>0?R:L;
                if(s.wallLeft)side=R;if(s.wallRight)side=L;
                Why="dodge "+name;
                lastDodge=t;return Dash|side;
            }
            if(!trustworthy && !face && dir!=0){
                Why="reacquire attack direction";lastTurn=t;return dir;
            }
            int counter=Counter(s,i,near,face,dir,gap,vertical,danger);
            if(counter>=0)return counter;
            if(!shelter&&s.hasEssence&&s.essenceCd<.001f&&gap<5.8f&&vertical<2.4f&&t-lastCall>24&&CommitEssence(s)){
                lastCall=t;Why="essence "+s.essence;return Ess|dir;
            }
            int swap=vertical<2.7f?ConsiderSwitch(s,near,gap,danger):0;
            if(swap!=0){
                Walk.ActionStudy.Consider(nav,s,swap|dir,danger,near,gap);
                lastSwap=t;Why="switch "+s.nextSkull;return swap|dir;}
            if(s.actionType=="Dash" && t-lastDodge<14)return 0;
            if(!face && !attacking && (near || (vertical<.78f && dy<1.28f && gap<(Has(s.skull,"Alchemist")?8.4f:baseSkul?7f:3.25f))) && t-lastTurn>4){
                Why="face "+name;lastTurn=t;return dir;
            }
            int skill=0;
            if(trustworthy && t-lastCast>11 && (!attacking||s.motionTime>.65f) && !s.invulnerability){
                if(baseSkul){
                    if(s.skill1Ready && !s.hasLooseHead && vertical<1.12f && gap<8.4f && face && dy<1.13f)skill=SkillA;
                    else if(s.skill2Ready && s.hasLooseHead&&Math.Abs(s.looseX-ex)<1.35f+w && Math.Abs(s.looseY-ey)<1.32f && vertical<1.2f)skill=SkillB;
                }else if((near||gap<(gh?2.9f:3.8f)&&vertical<1.07f)&&face&&(s.grounded||!power)){
                    skill=skills.Pick(s);
                }
            }
            if(skill!=0){
                lastCast=t;Why="cast "+(skill==SkillA?s.skill1:s.skill2);
                return skill;
            }
            if(Has(s.skull,"Alchemist")&&vertical<.82f && dy<1.46f && gap<opponents.AttackRange(s,i,8.4f)*estimatedContact.Scale() && t-hitAt<155 && s.grounded){
                Why="ranged "+name;
                if(s.actionType=="Skill"&&s.motionTime<.77f)return 0;
                if(s.grounded&&s.repeatedBasic){
                    if(!s.basicReady)return 0;
                    lastSwing=t;return Attack;
                }
                if(t-lastSwing>=4 && (priorKey&Attack)==0){
                    lastSwing=t;return Attack;
                }
                return 0;
            }
            if(near && (t-hitAt<65 || attacking || boss && t-hitAt<210)){
                Why="attack "+name;
                if(s.actionType=="Skill" && s.motionTime<.76f && t-lastCast<110)return 0;
                if(s.actionType=="BasicAttack"&&s.motionTime<.38f)return 0;
                if(s.grounded&&s.repeatedBasic){
                    if(!s.basicReady)return 0;
                    lastSwing=t;return Attack;
                }
                if(t-lastSwing>=4 && (priorKey&Attack)==0){
                    lastSwing=t;return Attack;
                }
                return 0;
            }
            if(attacking&&s.motionTime<.64f&&(t-lastSwing<15||t-lastCast<44)){
                Why="commit "+name;return 0;
            }
            if(danger && !s.dashReady && s.grounded && t-lastJump>24 && delay>2){
                lastJump=t;Why="vault";return Jump|dir;
            }
            if(boss && s.enemies[k+12]==0 && s.grounded && (s.wallRight&&dir==R||s.wallLeft&&dir==L) && vertical<1.75f && gap<3.6f){
                Why="strike exposed edge";return dir|Pulse(Attack,4);
            }
            int move;
            var goalPad=nav.Here(ex,ey,.56f);
            // A vertical strike requires ground below its take-off point.
            // For an offset thin platform, leave the intermediate jumps and
            // dash to the graph instead of walking straight into a lower pit.
            var footing=s.grounded?nav.Here(s.footX,s.footY,.31f):null;
            if(goalPad!=null && goalPad.thin && dy>4.71f && dy<5.75f && footing!=null&&footing.Gap(ex)<.11f&&Math.Abs(dx)<9f){
                move=dir;
                if(Math.Abs(dx)<3.15f && t-lastJump>8){move|=Jump;nav.Forget();}
            }else if(goalPad!=null&&goalPad.thin && !s.grounded && Math.Abs(dx)<3.35f&&dy>.9f&&dy<5.75f && t-lastJump<38){
                move=Dir(dx,.27f);
                if(s.airJumpCount==0&&s.vy<.6f&&t-lastJump>12)move|=Jump;
            }else move=nav.Go(s,ex,ey);
            if(Math.Abs(dx)<1.8f&&dy>1f && dy<4.6f && s.grounded &&t-lastJump>30 && (move&Down)==0 && (nav.Here(ex,ey)==null||boss)){
                move|=Jump;
            }
            if((move&Jump)!=0)lastJump=t;
            if(t-hitAt>=100 && near && s.grounded && t-lastJump>35){
                lastJump=t;move=dir|Jump;
            }
            if(near && !s.grounded && t-lastSwing>=6 && (move&Jump)==0){
                lastSwing=t;move|=Attack;
            }
            Why="hunt "+name+" "+nav.note;
            return move;
        }
    }
}
