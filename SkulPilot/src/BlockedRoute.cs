using System;
namespace SkulGym {
    // Clearance feedback is shared across targets behind the same obstruction.
    // A change of enemy ID must not make a failed crossing look successful.
    internal sealed class BlockedRoute {
        sealed class Region {
            internal int stamp=-1000,contacts;
            internal float limit,lo,hi;
            internal void Observe(int frame,float x,float y){
                if(frame-stamp>104||frame<stamp||Math.Abs(limit-x)>.25f){
                    contacts=0;lo=hi=y;limit=x;
                }
                if(stamp!=frame)contacts++;
                stamp=frame;lo=Math.Min(lo,y);hi=Math.Max(hi,y);
            }
            internal float Cost(int frame,int changed,float from,float goal){
                if(contacts<5 || frame-changed<108 || frame-stamp>200 || goal<limit+.62f || from>limit+.15f)return 0;
                float range=Math.Max(0,Math.Min(1,(goal-limit-.62f)/3.8f));
                float tried=Math.Min(1,contacts/46f);
                float vertical=Math.Min(1,Math.Max(0,hi-lo)/2.65f);
                float old=Math.Min(1,(frame-changed-108)/140f);
                float hold=Math.Min(1,(200-(frame-stamp))/64f);
                return 86f*range*tried*(.3f+.7f*vertical)*hold*old;
            }
        }
        Region left=new Region(),right=new Region();
        int changed,room=-1,last=-1,kills;
        float dealt;
        internal void Update(int tick,int area,int count,float damage,float foot,float height,float radius,bool stuckLeft,bool stuckRight,int input){
            if(room!=area||tick<last||count!=kills||damage>dealt+.05f||damage<dealt-.05f){
                changed=tick;left.contacts=right.contacts=0;
                left.stamp=right.stamp=-1000;
            }
            room=area;kills=count;dealt=damage;last=tick;
            if(foot<-left.limit-.22f)left.contacts=0;
            if(foot>right.limit+.22f)right.contacts=0;
            if(stuckLeft&&(input&1)!=0)left.Observe(tick,-foot+radius,height);
            if(stuckRight&&(input&2)!=0)right.Observe(tick,foot+radius,height);
        }
        internal float Cost(float player,float target){
            return player<target?right.Cost(last,changed,player,target):left.Cost(last,changed,-player,-target);
        }
    }
}
