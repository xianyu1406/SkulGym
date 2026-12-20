using System;
using System.Collections.Generic;

namespace SkulGym {
    // Failed attacks from below a surface do not say whether a strike at the
    // next foothold can reach it. Cache tested contacts within a room.
    internal sealed class ContactProbe {
        sealed class Memory {
            internal float quality,health;
            internal int visits,last,action;
            internal int previousStrike=-100;
            internal bool confirmed;
        }
        readonly Dictionary<int,Memory> objects=new Dictionary<int,Memory>();
        internal int trials,changes,responses;
        public void Clear(){objects.Clear();}
        public void Reset(){Clear();trials=changes=responses=0;}
        public bool Exhausted(int id){
            Memory item;return objects.TryGetValue(id,out item)&&item.visits>=118;
        }
        public void DifferentApproach(int id){
            objects.Remove(id);changes++;
        }
        public static float Quality(float x,float y,float radius,float height,float l,float b,float r,float top,int direction){
            if(!(r>l&&top>b&&height>.1f&&radius>.01f))return 0;
            if(direction>0?x>(l+r)*.5f:x<(l+r)*.5f)return 0;
            float h=Math.Min(height,top-b);
            float overlap=Math.Max(0,Math.Min(top,y+height)-Math.Max(b,y))/h;
            float gap=Math.Max(0,Math.Max(l-x,x-r)-radius);
            float near=Math.Max(0,1-gap/Math.Max(.28f,radius+.1f));
            return Math.Min(1,overlap)*near;
        }
        // Return 0 when normal pathfinding should retain control, otherwise a
        // motion command that keeps the player facing a visibly overlapping object.
        public int Try(int frame,int id,float hp,float alignment,int direction,bool facing,bool first,bool second,bool attacking){
            Memory v;
            if(!objects.TryGetValue(id,out v)){
                if(alignment<.46f)return 0;
                v=new Memory{health=hp,quality=alignment,last=-50};objects[id]=v;
            }
            if(frame==v.last)return v.action;
            if(hp<v.health-.05f){
                v.health=hp;v.visits=0;v.confirmed=true;responses++;
            }
            if(alignment<.46f)return 0;
            if(alignment>v.quality+.20f){
                v.quality=alignment;v.visits=0;changes++;
            }
            // Only count actual aligned probes. Time in menus and time spent
            // approaching this side of the obstacle do not use up the budget.
            if(v.visits>=118)return 0;
            if(v.visits==0)trials++;
            v.last=frame;v.visits++;
            int buttons=direction;
            if(facing && frame-v.previousStrike>=5){
                if(!attacking && !v.confirmed && v.visits>=39 && v.visits<=48 && first)buttons|=128;
                else if(!attacking && !v.confirmed && v.visits>=75 && v.visits<=84 && second)buttons|=256;
                else buttons|=64;
                v.previousStrike=frame;
            }
            v.action=buttons;return buttons;
        }
    }
    public sealed partial class State {
        public int obstructionTrials,alignedAgain,obstructionResponses;
    }
    internal static partial class Pilot {
        static readonly ContactProbe contact=new ContactProbe();
        sealed class AttemptsAtWall {
            internal int id,room,waitUntil,retreat,tries;
            internal int direction;
            internal string lastHead;
            internal float lastHealth,origin;
            internal void Start(State s,int actor,int dir,float hp){
                room=s.room;id=actor;direction=dir;lastHead=s.skull;
                lastHealth=hp;origin=s.footX;retreat=0;
            }
            // The transition has to be observed. An attempted switch during
            // recovery does not count as a different weapon.
            internal int Follow(State s){
                if(id==0||room!=s.room||s.frame>waitUntil||s.combat||s.dialogue||s.blocked||!s.cleared||s.enemyIds==null)return -1;
                int current=Array.IndexOf(s.enemyIds,id);
                if(current<0||s.enemies[current*13+4]<lastHealth-.05f){
                    contact.DifferentApproach(id);id=0;return -1;
                }
                float dx=EX(s,current)-s.footX;
                if(Math.Abs(dx)>3.2f||Math.Abs(EY(s,current)-s.footY)>2.2f)return -1;
                if(s.skull!=lastHead){
                    contact.DifferentApproach(id);id=0;stuckDoor=t;return -1;
                }
                if(!s.grounded)return -1;
                if(retreat>0&&s.frame<retreat&&Math.Abs(origin-s.footX)<1.3f){
                    var floor=nav.Here(s.footX,s.footY,.26f);
                    float next=s.footX+(direction==R?-1:1)*.65f;
                    if(floor!=null&&!floor.harm&&floor.Gap(next)<.03f){Why="create reach";return direction==L?R:L;}
                }
                if(retreat>0){
                    Why="test reach after spacing";
                    if((s.facing>0?R:L)!=direction)return direction;
                    return Pulse(Attack,6);
                }
                if(!s.swapReady||String.IsNullOrEmpty(s.nextSkull))return -1;
                Why="probe alternate weapon";return Pulse(Swap,8);
            }
        }
        static readonly AttemptsAtWall approachTest=new AttemptsAtWall();
        static int ProbeContact(State s,int original){
            int follow=approachTest.Follow(s);
            if(follow>=0 && (original & (OK|Use|Cancel|Down))==0)return follow;
            int input=original&3;
            if(input==0||input==3||(original&~(L|R|Jump))!=0 || !s.cleared || s.combat || s.enemyCount==0 ||
               s.blocked||s.dialogue||s.hp<=0||s.evasion||s.enemyBoxes==null || s.enemyIds==null ||
               !(input==L?s.wallLeft:s.wallRight))return original;
            float quality=.46f;int candidate=-1,dir=input==R?1:-1;
            var v=s.enemyBoxes;
            for(int i=0;i<s.enemyCount;i++){
                int k=i*13,j=i*4;
                if(s.enemies[k+7]!=5 || s.enemies[k+4]<=0 || s.enemies[k+5]<5 || s.enemies[k+12]!=0 || j+3>=v.Length)continue;
                float visibility=ContactProbe.Quality(s.footX,s.footY,s.halfWidth,s.bodyHeight,v[j],v[j+1],v[j+2],v[j+3],dir);
                if(visibility>quality){candidate=i;quality=visibility;}
            }
            if(candidate<0)return original;
            int objectId=s.enemyIds[candidate];
            if(contact.Exhausted(objectId)&&s.grounded&&t-idle>150 && s.frame>approachTest.waitUntil){
                if(approachTest.id!=objectId||approachTest.room!=s.room)approachTest.tries=0;
                approachTest.Start(s,objectId,input,s.enemies[candidate*13+4]);
                bool change=++approachTest.tries%2==1 && !String.IsNullOrEmpty(s.nextSkull)&&s.swapReady;
                approachTest.waitUntil=s.frame+(change?32:102);
                if(!change)approachTest.retreat=s.frame+25;
                nav.Forget();
                int probe=approachTest.Follow(s);
                if(probe>=0)return probe;
            }
            int key=contact.Try(s.frame,s.enemyIds[candidate],s.enemies[candidate*13+4],quality,input,
                s.facing==dir,!s.hasLooseHead&&s.skill1Ready,!s.hasLooseHead&&s.skill2Ready,
                s.actionType=="BasicAttack"||s.actionType=="Skill"||s.actionType=="JumpAttack");
            if(key==0)return original;
            Why="aligned obstacle contact";
            if((key&(SkillA|SkillB))!=0)lastCast=t;
            return key;
        }
    }
}
