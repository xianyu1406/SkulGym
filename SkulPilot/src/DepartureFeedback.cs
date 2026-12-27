using System;
using System.Collections.Generic;

namespace SkulGym {
    // The key can be read by the engine while the body has not left
    // its support. Estimate execution separately from flight geometry.
    internal sealed class DepartureFeedback {
        sealed class Evidence {
            double hit,miss;
            public void Update(bool left){
                hit=hit*.92+(left?1:0);
                miss=miss*.92+(left?0:1);
            }
            public float Estimate(float prior){
                return (float)((hit+2*prior)/(hit+miss+2));
            }
        }
        sealed class MotorMode {
            public Evidence pooled=new Evidence();
            public Dictionary<string,Evidence> local=new Dictionary<string,Evidence>();
            public float Estimate(string form){
                float p=pooled.Estimate(.70f);
                Evidence q;
                if(form!=null&&local.TryGetValue(form,out q))p=q.Estimate(p);
                return p;
            }
            public void Update(string form,bool left){
                pooled.Update(left);
                Evidence q;
                if(!local.TryGetValue(form,out q))local.Add(form,q=new Evidence());
                q.Update(left);
            }
        }
        readonly Dictionary<string,MotorMode> modes=new Dictionary<string,MotorMode>();
        MotorFrame prior;
        string mode,context;
        int lastTest=-100,stamp=-100;
        internal bool Unconfirmed {get;private set;}
        internal bool Departed {get;private set;}
        internal bool Stayed {get;private set;}
        internal bool Waiting {get;private set;}
        internal int Consecutive {get;private set;}
        internal float Chance {get;private set;}
        internal int Count {get;private set;}
        internal int Successes {get;private set;}
        internal void Observe(MotorFrame now,string phase,int issued){
            Unconfirmed=Departed=Stayed=Waiting=false;
            phase=phase??"";
            if(now.tick<=stamp){modes.Clear();Count=Successes=0;}
            bool adjacent=stamp+1==now.tick&&prior.room==now.room&&prior.form==now.form&&now.valid&&prior.valid;
            bool fresh=(issued&16)!=0&&(prior.held&16)==0;
            if(adjacent&&fresh&&prior.ground&&(issued&~(1|2|8|16))==0){
                // A ceiling response is evidence of a physical constraint,
                // not evidence against command availability.
                if(now.held!=issued||now.ceiling||prior.ceiling||String.IsNullOrEmpty(prior.form))Unconfirmed=true;
                else{
                    Departed=!now.ground;
                    Stayed=!Departed&&Math.Abs(now.y-prior.y)<.06f;
                    if(Departed||Stayed){
                        MotorMode m;
                        if(!modes.TryGetValue(mode,out m))modes.Add(mode,m=new MotorMode());
                        m.Update(prior.form,Departed);
                        Count++;if(Departed)Successes++;
                        lastTest=prior.tick;context=mode;
                        Consecutive=Departed?0:Consecutive+1;
                    }
                }
            }
            if(!adjacent||phase!=mode||now.tick-lastTest>20||!now.ground){
                lastTest=-100;Consecutive=0;context=null;
            }
            stamp=now.tick;prior=now;mode=phase;
            MotorMode group;
            Chance=modes.TryGetValue(phase,out group)?group.Estimate(now.form):.70f;
        }
        // Retry the rising edge when the response is plausible. A new
        // action or actor always gets an immediate observation opportunity.
        internal bool ShouldHold(){
            if(!prior.valid||!prior.ground)return false;
            int period=(int)Math.Ceiling(1.35/Math.Max(.1,Chance));
            period=Math.Min(12,Math.Max(2,period));
            Waiting=(prior.held&16)!=0||context==mode&&Consecutive>0&&stamp-lastTest<period;
            return Waiting;
        }
    }
}
