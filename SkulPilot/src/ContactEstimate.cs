using System;

namespace SkulGym {
    // Estimate whether continuing to strike from this relative position can
    // still produce contact. No actor, map or animation identifiers enter the
    // estimate. Only completed attack opportunities provide negative evidence.
    internal sealed class ContactEstimate {
        int room=-1,unit,seen=-10,pending=-1,lastDamage=-1;
        string build;
        float life,x,y,scale,missed,credited;
        bool correcting;
        public int trials,shifts,recovered;
        public void Reset(){
            room=-1;unit=0;seen=-10;pending=lastDamage=-1;
            build=null;missed=credited=0;correcting=false;trials=shifts=recovered=0;
        }
        void Rest(float dx,float dy,float size){
            x=dx;y=dy;scale=Math.Max(.18f,size);pending=-1;missed=credited=0;
        }
        public float Observe(int tick,int area,int id,string kit,float health,float dx,float dy,float radius,
                      bool canHit,bool committing,bool freshAttack){
            if(tick<seen)Reset();
            bool changed=room!=area||unit!=id||kit!=build||tick-seen>7;
            if(changed){
                room=area;unit=id;build=kit;correcting=false;
                lastDamage=-1;life=health;Rest(dx,dy,radius);
            }
            if(tick==seen)return missed;
            seen=tick;
            float drift=Math.Max(Math.Abs(dx-x),Math.Abs(dy-y));
            if(drift>scale){Rest(dx,dy,radius);}
            if(health<life-.01f){
                if(correcting)recovered++;
                correcting=false;lastDamage=tick;pending=-1;missed=0;
                credited=Math.Min(6,credited+1);
            }
            life=health;
            if(!canHit){pending=-1;missed=0;return 0;}
            // An opportunity is an attack plus a grace interval, never a count
            // of every frame of the attack. A held attack also has opportunities.
            const int cycle=42;
            if(pending>=0 && tick-pending>=cycle){
                trials++;
                if(lastDamage<pending){
                    float similarity=Math.Max(.12f,1-drift/scale);
                    missed+=similarity;
                }
                pending=-1;
            }
            if((freshAttack||committing)&&pending<0)pending=tick;
            return missed;
        }
        public float Scale(){
            // Shrink only after repeated failures. The prior is stronger when
            // recent strikes here have already dealt damage.
            if(missed<=1)return 1;
            float support=1.5f+credited;
            return support/(support+missed-1);
        }
        public bool Keep(float gap,float dy,float body,float targetHeight,float nominal,bool facing){
            float full=Scale();
            if(full>=1&&(facing||missed<1))return true;
            float reach=nominal*full;
            // Re-evaluate the vertical overlap as the contact prior weakens.
            float overlap=Math.Min(body,dy+targetHeight)-Math.Max(0,dy);
            float needed=(1-full)*Math.Min(body,targetHeight);
            if(facing&&gap<=reach&&overlap>=needed)return true;
            if(!correcting){correcting=true;shifts++;}
            return false;
        }
    }
}
