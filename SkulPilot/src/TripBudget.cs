using System;
using System.Collections.Generic;

namespace SkulGym {
    // Compare an optional benefit to extra travel and measured loss, in
    // the unit supplied by the caller. No level, pickup or actor taxonomy.
    internal sealed class TripBudget {
        internal struct Quote {
            internal float gain,extra,delay,opportunity,exposure;
            internal bool defer;
        }
        sealed class Access {
            internal float x,y,best,previous,loss,credit,largest;
            internal int tick;
        }
        readonly Dictionary<int,Access> approaches=new Dictionary<int,Access>();
        int last=-1,zone=-1,frames;
        float spent,previous;
        bool active;
        internal float Rate {get{return frames>0?spent/frames:0;}}
        // Use only the current run. A cumulative loss at the time a save
        // was opened is not a cost of agent actions in the new episode.
        internal void Begin(int tick,int room,float total,bool measured){
            if(tick<=last){
                spent=0;frames=0;active=false;approaches.Clear();
            }
            if(room!=zone)approaches.Clear();
            if(active&&measured&&last+1==tick&&room==zone&&total>=previous){
                spent+=total-previous;frames++;
            }
            previous=total;active=measured;last=tick;zone=room;
        }
        internal static float Distance(float x,float y,float a,float b){
            float w=x-a,h=y-b;return (float)Math.Sqrt(w*w+h*h);
        }
        // Compare via and direct paths to the SAME alternative. Use the
        // least detour across available alternatives, including a visible
        // gate which must be approached before it can be interacted with.
        internal static float Detour(float x,float y,float u,float v,float gx,float gy,float reach){
            return Math.Max(0,Distance(x,y,u,v)+Distance(u,v,gx,gy)-Distance(x,y,gx,gy)-2*reach);
        }
        internal void Attempt(int id,float x,float y,float distance,float width){
            if(!active||distance<0)return;
            Access a;
            if(!approaches.TryGetValue(id,out a)||Distance(x,y,a.x,a.y)>width){
                approaches[id]=new Access{x=x,y=y,previous=previous,tick=last,best=distance};
                return;
            }
            if(last==a.tick)return;
            if(a.tick+1==last){
                float gain=Math.Max(0,a.best-distance),loss=Math.Max(0,previous-a.previous);
                // One body width of forward progress removes the majority
                // of exposure from the obstruction left behind.
                float retain=(float)Math.Exp(-gain/Math.Max(.1f,width));
                a.loss=a.loss*retain+loss;a.credit=a.credit*retain+gain;
                a.largest=Math.Max(a.largest*retain,loss);
            }
            a.best=Math.Min(a.best,distance);a.previous=previous;a.tick=last;
        }
        internal Quote Price(int id,float x,float y,float distance,float width,float delta,
                              float speed,float reward,bool contact,bool timePrice=true,bool pathPrice=true){
            var q=new Quote{gain=reward,extra=delta};
            if(contact||!active||reward<=0||width<=0||speed<=0||delta<0||float.IsInfinity(delta))return q;
            q.delay=delta/speed;
            q.opportunity=timePrice?Rate*q.delay:0;
            Access a;
            if(pathPrice&&approaches.TryGetValue(id,out a)&&Distance(a.x,a.y,x,y)<=width){
                float unearned=Math.Max(0,Math.Min(a.best,distance)-width);
                // A single hit is not enough to attribute recurring route cost.
                // Measure the exposure which survives removal of the largest
                // individual loss, with the same progress discount.
                q.exposure=Math.Max(0,a.loss-a.largest)*unearned/(width+a.credit);
            }
            // The two costs overlap. Use the stronger estimate, not a sum.
            q.defer=Math.Max(q.exposure,q.opportunity)>q.gain;
            return q;
        }
    }
}
