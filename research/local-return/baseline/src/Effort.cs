using System;
using System.Collections.Generic;
namespace SkulGym {
    // Account for effort by target rather than by the last uninterrupted trip.
    // A nearby alternative can otherwise reset the patience for every objective.
    internal sealed class PursuitCosts {
        sealed class Visit {
            public int frame,work,limit;
            public float x,y,closest;
        }
        readonly Dictionary<int,Visit> visits=new Dictionary<int,Visit>();
        public int expired;
        public void Begin(){visits.Clear();expired=0;}
        static bool Better(Visit old,float x,float y,float distance){
            return Math.Abs(old.x-x)>.9f||Math.Abs(old.y-y)>.9f||distance<old.closest-.75f||distance<2.45f;
        }
        public bool Defer(int id,float x,float y,float distance,bool prompt){
            Visit old;
            if(!visits.TryGetValue(id,out old))return false;
            if(prompt||Better(old,x,y,distance)){visits.Remove(id);return false;}
            return old.work>=old.limit;
        }
        public void Spend(int id,float x,float y,float distance,int now,int patience){
            if(distance<2.45f){visits.Remove(id);return;}
            Visit v;
            if(!visits.TryGetValue(id,out v)||Better(v,x,y,distance)){
                visits[id]=new Visit{frame=now,x=x,y=y,closest=distance,limit=patience,work=1};return;
            }
            int effort=Math.Max(0,Math.Min(1,now-v.frame));
            v.frame=now;
            if(v.work<v.limit && v.work+effort>=v.limit)expired++;
            v.work+=effort;
        }
    }
}
