// Experimental, opt-in exploration of additional rooms. Read local geometry and
// the game's current clue bits, never invoke a trigger or record a clue here.
using System;
using System.IO;
using System.Collections.Generic;
using UnityEngine;
using HarmonyLib;
using U=UnityEngine.Object;
namespace SkulGym {
    internal static partial class Pilot {
        internal sealed class Fragments {
            static readonly Type markerType=AccessTools.TypeByName("Runnables.HiddenBossCluesSetter");
            static readonly System.Reflection.FieldInfo mark=markerType==null?null:AccessTools.Field(markerType,"_clueType");
            static readonly bool enabled=Environment.GetEnvironmentVariable("PILOT_RELIC")=="collect";
            int room=-1,index,scans,seal=-1,since=-1,age=-1,pressed,calls,lastRise;
            float x,y,anchor,level,oldX;
            int stuck;
            bool active,ending,boost,started;
            string kind;
            Transform origin,gate,place;
            public void Clear(){room=-1;active=ending=started=false;since=seal=-1;}
            void Begin(State s){
                kind="";room=s.room;index=-1;
                age=t;since=seal=-1;scans=pressed=calls=stuck=0;lastRise=-180;oldX=s.footX;
                origin=gate=place=null;anchor=level=0;
                active=ending=boost=started=false;
            }
            void Log(State s,string line){
                if(String.IsNullOrEmpty(folder))return;
                File.AppendAllText(Path.Combine(folder,"side-route.log"),t+"\t"+s.room+"\t"+s.map+"\t"+kind+"\t"+s.clues+"\t"+line+"\n");
            }
            bool Find(State s){
                scans++;
                if(markerType==null||mark==null)return false;
                foreach(var instance in QueryAudit.Of(markerType,"QuestWalk")){
                    var item=instance as Component;if(!item||!item.gameObject.activeInHierarchy)continue;
                    object key=mark.GetValue(item);int which=Convert.ToInt32(key);
                    if(which<0 || which>=6 || (s.clues&(1<<which))!=0)continue;
                    var q=item.transform;Transform root=q;
                    while(root.parent!=null && root.name!="HiddenCrack")root=root.parent;
                    if(!root.parent||root.name!="HiddenCrack")continue;
                    origin=root.parent;index=which;kind=key.ToString();
                    x=q.position.x;y=q.position.y;anchor=x;level=y;
                    if(s.bounds!=null&&s.bounds.Length==4&&(x<s.bounds[0]-1||x>s.bounds[2]+1))continue;
                    if(kind=="Chapter1_Entry1_2")place=origin.Find("Clue/PoisonMushroom/Platform");
                    if(kind=="Chapter1_Boss")place=origin.Find("Clue/Shovel/Open Process/Colliders/Land");
                    if(kind=="BlackMarket"){
                        place=origin.Find("Clue Event/Sleeping Cat/Body");
                        gate=origin.Find("Clue Event/Block");
                    }
                    if(kind=="Chapter4_Adventurer")place=origin.Find("Clue/CannonJump/Platform");
                    if(place!=null){
                        anchor=place.position.x;level=place.position.y;
                        var c=place.GetComponent<Collider2D>();
                        if(c!=null&&c.enabled&&c.bounds.size.x>.1f){
                            anchor=c.bounds.center.x;level=c.bounds.max.y;
                        }
                    }
                    active=true;Log(s,"observed "+x+" "+y+" | "+anchor+" "+level);return true;
                }
                return false;
            }
            int Go(State s,float a,float b,string reason){
                int mv=nav.Go(s,a,b,true);
                Why=reason+" "+nav.note;
                return mv;
            }
            int Through(){
                if((priorKey&Down)==0)return Down;
                if((priorKey&Jump)==0&&t-lastRise>9){lastRise=t;return Down|Jump;}
                return Down;
            }
            int Spring(State s){
                float px=s.footX,py=s.footY;
                if(!place)return -1;
                if(ending){
                    if(py<level+6){active=false;nav.Forget();return -1;}
                    if(py>level+12.0f || Math.Abs(px-anchor)>1.15f)
                        return Go(s,anchor,level+12.57f,"return to spring");
                    Why="drop past spring";
                    if(s.grounded)return Through();
                    return R;
                }
                if(py>level+11.65f&&s.grounded || boost&&py>level+10&&px>anchor+1.2f)
                    return Go(s,x,y,"upper ledges");
                if(py<=level+2.7f&&s.grounded&&Math.Abs(px-anchor)<.44f&&py>level+.3f){
                    Why="descend to spring";return Through();
                }
                if(s.vy>15)boost=true;
                if(boost&&!s.grounded){
                    Why="ride hidden spring";
                    if(py>level+12.65f)return R;
                    int d=Dir(anchor-px,.18f);
                    if(s.vy<3.1f && s.airJumpCount==0 && t-lastRise>12 && !s.ceiling){lastRise=t;d|=Jump;}
                    return d;
                }
                if(s.grounded&&py<level+7)boost=false;
                if(py<level+4 && Math.Abs(px-anchor)<2.5f)return Dir(anchor-px,.18f);
                return Go(s,anchor,level+1.55f,"find spring");
            }
            int Dig(State s){
                if(!place)return -1;
                float gap=anchor-s.footX;
                if(ending){
                    if(s.footY>level-.85f){active=false;nav.Forget();return -1;}
                    return Go(s,anchor-.1f,level,"leave excavated room");
                }
                if(s.footY<level-1.25f){
                    if(s.footY<level-4.6f)return Go(s,x,y,"inspect chamber");
                    return Dir(gap,.24f);
                }
                if(Math.Abs(gap)>.55f)return Go(s,anchor,level,"align with mark");
                Why="land on mark";
                if(Math.Abs(gap)>.15f)return Dir(gap,.11f);
                if(s.grounded&&t-lastRise>13 && (priorKey&Jump)==0){
                    lastRise=t;calls++;return Jump;
                }
                if(calls>=7&&!s.grounded&&s.airJumpCount==0&&!s.ceiling&&Math.Abs(s.vy)<1&&t-lastRise>14){
                    lastRise=t;return Jump;
                }
                return 0;
            }
            int BreakWall(State s){
                if(ending){active=false;nav.Forget();return -1;}
                float delta=x-s.footX;int dir=Dir(delta);
                bool beyond=true;
                for(int i=0;i<s.objectCount;i++)if(ExitOnMap(s,i) && (X(s,i)-s.footX)*delta>0)beyond=false;
                if(beyond&&s.grounded&&s.footY>=y-1.3f&&Math.Abs(delta)>1 && (stuck>=5||s.wallLeft&&dir==L||s.wallRight&&dir==R)){
                    Why="probe blocked route";
                    int boost=t%90==0&&s.skill1Ready?SkillA:0;
                    return dir|(boost==0?Pulse(Attack,5):boost);
                }
                return Go(s,x,y,"inspect barrier");
            }
            int Passage(State s){
                float px=s.footX,py=s.footY;
                if(!place)return -1;
                if(ending){
                    if(py>y+13){active=false;nav.Forget();return -1;}
                    if(px>anchor-1.85f || py<level+2 && px>anchor-8){
                        Why="ride return platform";
                        if(s.grounded && Math.Abs(py-level)<.38f)pressed=t;
                        if(pressed>0 && t-pressed<155)return 0;
                        if(s.grounded && py<level-.5f && Math.Abs(px-anchor)<.6f && t-lastRise>23 && (priorKey&Jump)==0){
                            lastRise=t;return Jump|Dir(anchor-px,.12f);
                        }
                        return Dir(anchor-px,.15f);
                    }
                    return Go(s,anchor,level,"find return platform");
                }
                if(py>=y+16){
                    // Seek the first open shaft strictly between the current platform and the destination.
                    float hole=0,nearest=1000;
                    foreach(var f in nav.floors)foreach(var g in nav.floors){
                        float gap=g.l-f.r;
                        if(gap<1.25f||gap>4.8f||Math.Abs(g.y-f.y)>4.4f||f.y<y+16||g.y<y+16||g.y>y+28)continue;
                        float h=.5f*(g.l+f.r);
                        if(h>x-.5f)continue;
                        bool filled=false;
                        foreach(var floor in nav.floors)if(floor.Gap(h)<.18f&&Math.Abs(floor.y-f.y)<4){filled=true;break;}
                        if(filled)continue;
                        float cost=Math.Abs(h-px)+Math.Abs(py-f.y);
                        if(cost<nearest){nearest=cost;hole=h;}
                    }
                    if(nearest<990){
                        Why="enter open shaft";
                        int d=Dir(hole-px,.08f);
                        if((s.wallLeft&&d==L||s.wallRight&&d==R)&&s.grounded&&t-lastRise>20){lastRise=t;return d|Jump;}
                        return d;
                    }
                }
                if(!s.grounded && py>y+.5f && px<x-.4f){
                    Why="steer through shaft";
                    // Slow vertical descent where the first side platform begins.
                    Walk.Floor near=null;
                    foreach(var f in nav.floors){
                        if(f.l<px-.05f || f.l>px+4 || f.y<y || f.y>y+15 || f.y<py-5 || f.y>py+.1f)continue;
                        if(near==null||f.l<near.l)near=f;
                    }
                    if(near!=null && s.vy< -8 && py-near.y<Math.Max(.75f,3.1f-s.bodyHeight*1.1f)){
                        if(s.dashReady && s.facing>0 && t-lastDodge>18){lastDodge=t;return Dash|R;}
                        if(s.airJumpCount==0 && t-lastRise>18 && !s.ceiling && (priorKey&Jump)==0){lastRise=t;return Jump|R;}
                    }
                    return R;
                }
                return Go(s,x,y,"lower passage");
            }
            int Market(State s){
                if(!place)return -1;
                float px=s.footX,py=s.footY;
                if(ending){
                    if(py>=level-.5f){active=false;nav.Forget();return -1;}
                    if(Math.Abs(px-anchor)<.55f&&s.grounded){
                        Why="leave market shaft";return Pulse(Jump,9);
                    }
                    return Go(s,anchor,level,"return to market");
                }
                bool open=gate==null||!gate.gameObject.activeInHierarchy;
                if(pressed==0 && !open){
                    for(int i=0;i<s.objectCount;i++)if(Has(s.objectNames[i],"CatFood")){
                        if(Popup(s,i)&&Usable(s,i)>0){
                            Why="offer food";int use=DoUse();if(use!=0){pressed=t;nav.Forget();}return use;
                        }
                        return Go(s,X(s,i),Y(s,i),"reach feeder");
                    }
                    return -1;
                }
                if(!open && pressed>0&&t-pressed>1200&&py>level-1){
                    if(++calls>1){active=false;nav.Forget();return -1;}
                    pressed=0;return 0;
                }
                if(py>level-1.45f){
                    if(Math.Abs(px-anchor)>.27f){
                        if(py<level+.65f && Math.Abs(px-anchor)>4.5f&&s.dashReady&&s.facing==(px<anchor?1:-1)&&!s.evasion&&t-lastDodge>=13){
                            Why="reach opening";lastDodge=t;return Dash|Dir(anchor-px);
                        }
                        return Go(s,anchor,level,"reach opening");
                    }
                    Why="wait for opening";return open?Through():0;
                }
                if(!boost && py<=y+4.25f)boost=true;
                if(!boost && py>y+4.0f){
                    Why="through market floor";return s.grounded?Through():Dir(anchor-px,.2f);
                }
                if(py<level-3.5f&&px>x+.35f&&(!s.wallLeft||!s.grounded)){Why="enter market cellar";return L;}
                return Go(s,x,y,"market cellar");
            }
            int Shrine(State s){
                if(s.clues!=63||s.hiddenSeen||s.combat||s.hp<=0)return -1;
                if(room!=s.room||t<age)Begin(s);
                if(t-age>4700)return -1;
                int dormant=-1;
                for(int i=0;i<s.enemyCount;i++){
                    if(Has(s.enemyNames[i],"DarkSkul")&&s.enemies[13*i+4]>0)dormant=i;
                    else if(s.enemies[13*i+7]<=4 && s.enemies[13*i+4]>0 && s.enemies[13*i+8]>.05f)return -1;
                }
                if(dormant<0)return -1;
                for(int j=0;j<s.objectCount;j++){
                    if(Usable(s,j)==0)continue;
                    string n=s.objectNames[j];
                    if(n.StartsWith("SuperInscriptionBox/"))return -1;
                    if(s.prices[j]==0 && Popup(s,j) && (n.StartsWith("InteractionInvoker/")||n.StartsWith("PressInteractionInvoker/")) &&
                        !Has(n,"DLC")&&!Has(n,"Portalto")&&!Has(n,"NextMap")&&s.interacting==s.objectIds[j]){
                        Why="investigate opened passage";
                        int use=DoUse();
                        if(use!=0){LogChoice(s,"inspect "+n,true);waitLoot=t+70;}
                        return use;
                    }
                }
                float across=EX(s,dormant);
                if(s.bounds==null||s.bounds.Length<4 || across<s.bounds[0]||across>s.bounds[2])return -1;
                if(Math.Abs(s.footX-across)<1.1f){
                    if(pressed==0)pressed=t;
                    if(t-pressed>180)return -1;
                    Why="wait for shrine";return 0;
                }
                return Go(s,across,EY(s,dormant),"approach shrine");
            }
            internal int Step(State s,ref int choice){
                if(!enabled||s.difficulty<0)return -1;
                int zone=Chapter(s);
                if(zone==6)return Shrine(s);
                if(zone<1||zone>4)return -1;
                if(room!=s.room || t<age)Begin(s);
                if(!active&&scans<3&&t-age>=scans*90)Find(s);
                if(active)ArbitrationTrace.Observe(s,index,kind);
                if(!active||!origin||since>=0&&t-since>4800 || seal>=0&&t-seal>1450){
                    ArbitrationTrace.Note(!origin?"object_absent":"elapsed");
                    return -1;
                }
                if(!ending && (s.clues&(1<<index))!=0){
                    Log(s,"confirmed");ending=true;seal=t;nav.Forget();
                }
                if(ending){
                    // This interaction belongs to the clue we just resolved.
                    // It cannot release a wave or open a gate on the return trip.
                    for(int i=0;i<s.objectCount;i++)if(s.objectNames[i].StartsWith("InteractionInvoker/") &&
                       Math.Abs(X(s,i)-x)<4 && Math.Abs(Y(s,i)-y)<2.6f && s.prices[i]==0)
                        skip[s.objectIds[i]]=Int32.MaxValue;
                }
                if(!ending && kind=="Chapter1_Boss"){
                    if(s.enemyCount>0&&Array.IndexOf(s.enemyNames,"Yggdrasil")>=0 || s.bossKills<=0 || s.footY<level-5 && since<0)return -1;
                    if(!s.cleared&&s.enemyCount>0)return -1;
                    // The chest removes the collision wall in front of the marked ledge.
                    // Keep the ordinary loot policy until reaching its side of the arena.
                    if(!started && (s.footX<anchor-6.0f || s.footY<level-.7f))return -1;
                }
                if(s.combat && s.enemyCount>0 && kind!="Chapter4_Adventurer" && kind!="Chapter1_Boss"){
                    // Ask the normal selector once. A stale detector alone cannot
                    // tell which of the visible actors can presently be fought.
                    choice=Enemy(s);
                    ArbitrationTrace.Choice(choice);
                    bool hold=ConcurrentObjectives.YieldsToCombat(!ArbitrationTrace.RequireOpponent,choice);
                    ArbitrationTrace.Note(choice>=0?"selected":hold?"presence":"resume");
                    if(hold)return -1;
                }
                if(!started){started=true;since=t;nav.Forget();Log(s,"pursue");}
                if(Math.Abs(s.footX-oldX)<.006f)stuck++;else stuck=0;
                oldX=s.footX;
                if(kind=="Chapter1_Entry1_2")return Spring(s);
                if(kind=="Chapter1_Boss")return Dig(s);
                if(kind=="Chapter2_Boss_Terminal")return BreakWall(s);
                if(kind=="Chapter4_Entry"){
                    if(ending){active=false;nav.Forget();return -1;}
                    return Go(s,x,y,"inspect side path");
                }
                if(kind=="Chapter4_Adventurer")return Passage(s);
                if(kind=="BlackMarket")return Market(s);
                return -1;
            }
        }
        static readonly Fragments cluesPath=new Fragments();
    }
}
