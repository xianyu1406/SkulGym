using System;
namespace SkulGym {
    // Order-independent reduction for a set of equivalent, already approved goals.
    // Recompute from visible geometry each step: no state carried across saves,
    // earlier rooms or prior decisions. Never changes what is eligible.
    internal struct ApproachChoice {
        bool present, immediate;
        double distance, horizontal, vertical;
        int index, key;
        internal int Index { get { return present?index:-1; } }
        internal void Offer(int slot,int id,bool ready,float dx,float dy){
            if(float.IsNaN(dx)||float.IsInfinity(dx)||float.IsNaN(dy)||float.IsInfinity(dy))return;
            double x=dx,y=dy,travel=x*x+y*y;
            if(present){
                if(ready!=immediate){if(!ready)return;}
                else if(travel!=distance){if(travel>distance)return;}
                else if(x!=horizontal){if(x>horizontal)return;}
                else if(y!=vertical){if(y>vertical)return;}
                else if(id>=key)return;
            }
            present=true;index=slot;key=id;immediate=ready;
            distance=travel;horizontal=x;vertical=y;
        }
    }
}
