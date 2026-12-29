using System;
using B=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;

namespace SkulGym {
    // No action is sent by this evaluator. A result describes only the
    // *next* command; all later actions are simulated from the initial state.
    internal sealed class ArrivalWindow {
        internal const int ThreatSteps=JointHorizon.Horizon;
        internal const int Last=4*ThreatSteps;
        internal const int Branches=6,Variants=5;
        internal const int Ground=1,Air=2,Down=3;
        internal static readonly int[] Delays={-1,0,2,4,8};
        internal enum Denial {
            Pass, Body, Target, Missing, Busy, Resources, Roof, Intent, Estimate,
            NoLaunch, OpenEnd, ChangesSupport, HardContact, StaticDanger,
            Unpriced, NewThreat, NoEarlier, LostWindow, CanWait
        }
        internal struct Input {
            internal B body;
            internal D physics;
            internal int command,previous,kind,counts;
            internal double probability;
            internal bool valid,controllerChanged,evading,registered,hazardsKnown;
            internal float reach;
            internal JointHorizon.Candidate target;
        }
        internal struct Estimate {
            internal int first,contacts,landing,surface,wall,roof,terrain,steps;
            internal bool launched,unpriced;
            internal ulong low,high;
            internal bool ContainsAll(Estimate other){
                return (other.low&~low)==0 && (other.high&~high)==0;
            }
        }
        internal struct Outcome {
            internal Denial reason;
            internal int tested,steps,key,branch,wait;
            internal bool suggested;
            internal int minAdvance,minContacts,landingMin,landingMax,support;
        }
        internal readonly Estimate[] forecasts=new Estimate[Branches*Variants];
        static bool Finite(float x){return !Single.IsInfinity(x)&&!Single.IsNaN(x);}
        static int Press(int kind){return kind==Down?24:16;}
        static bool HasGround(int k,MotionWorld w){return k>=0&&k<w.decks.Length;}
        internal static Denial Eligible(Input v,MotionWorld w,JointHorizon danger){
            var b=v.body;var enemy=v.target;
            if(!v.valid||v.controllerChanged||!Finite(b.x+b.y+b.width+b.height+b.vy)||b.width<=0||b.height<=0)
                return Denial.Body;
            if(enemy.hidden||enemy.id==0||!Finite(enemy.x+enemy.y+enemy.half+enemy.height+enemy.vx+enemy.vy+v.reach)||
               enemy.half<=.04f||enemy.height<=.08f||v.reach<=0)return Denial.Target;
            if(w==null||danger==null||danger.overflow||!v.hazardsKnown||danger.hazardCount<0||
               danger.hazardCount>JointHorizon.MaxDanger||b.floor>=w.decks.Length)return Denial.Missing;
            if((v.command&~3)!=0||v.command==3||(v.previous&16)!=0||v.evading||b.dashLeft>0)return Denial.Busy;
            if(!v.registered||v.kind<Ground||v.kind>Down)return Denial.Intent;
            if(b.ceiling)return Denial.Roof;
            if(v.kind==Air?(b.floor>=0||b.airLeft<=0):(!HasGround(b.floor,w)||(v.kind==Down&&!w.decks[b.floor].thin)))
                return Denial.Resources;
            if(!(v.probability>=.8&&v.probability<=1.0)||v.counts<3)return Denial.Estimate;
            for(int j=0;j<danger.hazardCount;j++){
                var h=danger.hazards[j];
                if(!Finite(h.x+h.y+h.w+h.h+h.vx+h.vy+h.ux+h.uy+h.rx+h.ry+h.amount)||
                   h.w<0||h.h<0||h.start>h.end||h.amount<0)return Denial.Unpriced;
            }
            return Denial.Pass;
        }
        static bool Reached(B b,JointHorizon.Candidate target,float x,float y,float radius){
            float dx=x-b.x,dy=y-b.y;
            return (Math.Abs(dx)<=target.half||b.facing*dx>0)&&
                Math.Abs(dx)<=target.half+radius&&dy<=b.height+.45f&&-dy<=target.height+.65f;
        }
        static int Toward(float x,B b,D d){
            float pad=(b.floor>=0?d.walk:d.air)*.54f;
            return x-b.x>pad?2:b.x-x>pad?1:0;
        }
        static Estimate Project(Input v,MotionWorld w,JointHorizon danger,int delay,int branch){
            var a=new Estimate{first=ThreatSteps+1,surface=-1,landing=-1};
            bool moving=branch>=3;
            int speed=branch%3;
            float ratio=speed==0?1f:speed==1?.96f:1.04f;
            var b=v.body;var q=v.target;var d=v.physics;
            bool left=b.floor<0;
            for(int t=1;t<=Last;t++){
                int prediction=moving?Math.Min(t,6):0;
                float ex=q.x+q.vx*prediction,ey=q.y+q.vy*prediction;
                int key=t==1?v.command:Toward(ex,b,d);
                if(t-1==delay){
                    if(v.kind==Air?(b.floor>=0||b.airLeft<1):(b.floor!=v.body.floor||left))break;
                    key|=Press(v.kind);
                }
                w.Step(ref b,d,key,ratio);a.steps=t;
                if(t-1==delay)a.launched=v.kind==Down?b.dropped:b.launched;
                if(b.ceiling)a.roof++;
                if(b.wall)a.wall++;
                if(w.Exposed(b)||(b.floor>=0&&w.decks[b.floor].harm))a.terrain++;
                if(b.floor<0)left=true;
                if(a.landing<0&&b.floor>=0&&(delay<0||a.launched&&left&&t>delay)){
                    a.landing=t;a.surface=b.floor;
                }
                if(t<=ThreatSteps){
                    for(int j=0;j<danger.hazardCount;j++){
                        var h=danger.hazards[j];
                        if(!h.Contains(b,t))continue;
                        if(h.amount<=0)a.unpriced=true;
                        if(j<64)a.low|=1UL<<j;else a.high|=1UL<<(j-64);
                    }
                    if(Reached(b,q,ex,ey,v.reach)){
                        if(a.contacts==0)a.first=t;
                        a.contacts++;
                    }
                }
                if(t>=ThreatSteps&&(delay<0||a.landing>=0))break;
            }
            return a;
        }
        static Denial Safety(Estimate src,Estimate alt,int surface){
            if(!alt.launched)return Denial.NoLaunch;
            if(alt.landing<0||alt.surface<0)return Denial.OpenEnd;
            if(alt.surface!=surface)return Denial.ChangesSupport;
            if(alt.roof!=0||alt.wall!=0)return Denial.HardContact;
            if(alt.terrain!=0)return Denial.StaticDanger;
            if(alt.unpriced||src.unpriced)return Denial.Unpriced;
            if(!src.ContainsAll(alt))return Denial.NewThreat;
            return Denial.Pass;
        }
        internal Outcome Compare(Input v,MotionWorld world,JointHorizon hazards){
            Array.Clear(forecasts,0,forecasts.Length);
            var r=new Outcome{reason=Eligible(v,world,hazards),key=v.command,branch=-1,wait=-1,
                support=-1,minAdvance=ThreatSteps+1,minContacts=ThreatSteps+1,landingMin=Last+1,landingMax=-1};
            if(r.reason!=Denial.Pass)return r;
            for(int k=0;k<Variants;k++)for(int j=0;j<Branches;j++){
                var x=Project(v,world,hazards,Delays[k],j);
                forecasts[Branches*k+j]=x;r.tested++;r.steps+=x.steps;
            }
            r.support=forecasts[Branches].surface;
            for(int j=0;j<Branches;j++){
                var src=forecasts[j];var e=forecasts[Branches+j];
                r.minAdvance=Math.Min(r.minAdvance,src.first-e.first);
                r.minContacts=Math.Min(r.minContacts,e.contacts-src.contacts);
                r.landingMin=Math.Min(r.landingMin,e.landing);r.landingMax=Math.Max(r.landingMax,e.landing);
                var why=Safety(src,e,r.support);
                if(why==Denial.Pass&&src.first-e.first<1)why=Denial.NoEarlier;
                if(why==Denial.Pass&&e.contacts<src.contacts)why=Denial.LostWindow;
                if(r.reason==Denial.Pass&&why!=Denial.Pass){r.reason=why;r.branch=j;}
            }
            if(r.reason!=Denial.Pass)return r;
            for(int k=2;k<Variants;k++){
                bool defer=true;int surface=forecasts[k*Branches].surface;
                for(int j=0;j<Branches&&defer;j++){
                    var e=forecasts[Branches+j];var wait=forecasts[k*Branches+j];
                    defer=Safety(forecasts[j],wait,surface)==Denial.Pass &&
                          wait.first<=e.first&&wait.contacts>=e.contacts;
                }
                if(defer){r.reason=Denial.CanWait;r.wait=Delays[k];return r;}
            }
            r.suggested=true;r.key=v.command|Press(v.kind);
            return r;
        }
    }
}
