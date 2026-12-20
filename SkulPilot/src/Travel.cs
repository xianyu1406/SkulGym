using System;
namespace SkulGym {
    internal sealed partial class Walk {
        // Optional errands have a cost even if the destination is directly overhead.
        // Count the horizontal detour to the first take-off point on the chosen path.
        // Use the actual pathfinder, so switching to a new platform changes the estimate.
        internal float ApproachDetour(State s,float x,float y){
            if(!s.grounded || edges==null)return 0;
            var a=Here(s.footX,s.footY,.44f);var b=Target(x,y);
            if(a==null||b==null||a==b)return 0;
            var h=Next(a,b,s.footX,x);
            if(h==null)return 0;
            float offset=h.from-s.footX,dx=x-s.footX;
            return Math.Max(0,Math.Abs(offset)+Math.Abs(dx-offset)-Math.Abs(dx));
        }
    }
}
