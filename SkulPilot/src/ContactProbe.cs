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
        static int ProbeContact(State s,int original){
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
