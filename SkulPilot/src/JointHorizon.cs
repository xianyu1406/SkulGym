using System;

namespace SkulGym {
    // A short-horizon option is a sequence of intended inputs, not a teleport,
    // a change in the real clock or a promise that an attack will connect.
    internal sealed class JointHorizon {
        internal const int Horizon=22,Future=120,MaxTargets=24,MaxDanger=80;
        const int L=1,R=2,Down=8,Jump=16,Dash=32;
        internal struct Candidate {
            internal int id,slot,deck;
            internal float x,y,vx,vy,half,height,gapX,gapY,prior;
            internal bool hidden;
        }
        internal struct Exposure {
            // World coordinates, in game units per control, with optional oriented axes.
            internal float x,y,vx,vy,w,h,amount,ux,uy,rx,ry;
            internal int start,end;
            internal bool Contains(MotionWorld.Body b,int tick){
                if(tick<start||tick>end)return false;
                float half=b.width+.075f,body=b.height*.5f+.04f;
                float dx=x+vx*tick-b.x,dy=y+vy*tick-b.y-.5f*b.height;
                if(Math.Abs(dx)>w+half||Math.Abs(dy)>h+body)return false;
                if(rx<=0||ry<=0)return true;
                float a=Math.Abs(ux),c=Math.Abs(uy);
                return Math.Abs(dx*ux+dy*uy)<=rx+a*half+c*body &&
                       Math.Abs(dy*ux-dx*uy)<=ry+c*half+a*body;
            }
        }
        internal struct Context {
            internal MotionWorld.Body body;
            internal MotionFeedback.Dynamics dynamics;
            internal float health,shield,reach;
            internal int protectedSteps,dashSafety,attackDelay;
            // Same form, completed instances only. No labels in the active window.
            internal int trials,landed;
            internal bool canJump;
        }
        internal struct Sequence {
            internal int dir,press,after;
            internal int Keys(int age){
                int key=dir<0?L:dir>0?R:0;
                if(age==after)key|=press;
                return key;
            }
            internal bool Possible(Context s,MotionWorld world) {
                if(press==0)return true;
                if(press==Dash){
                    if(!s.body.canDash||s.body.dashLeft>0||dir==0)return false;
                    if(after==0 && s.body.facing!=dir)return false;
                    return true;
                }
                if(!s.canJump)return false;
                if(press==(Jump|Down))
                    return s.body.floor>=0&&world.decks[s.body.floor].thin;
                return s.body.floor>=0||s.body.airLeft>0;
            }
        }
        internal struct Outcome {
            internal int path,actor,first,window,floor,clipped;
            internal float risk,loss,remaining,progress,finishX,finishY,score,attackOnly;
            internal bool lethal,unpriced;
        }
        internal struct Result {
            internal bool valid,unanimous;
            internal int selected,baseIndex,calls,nominal,slow,fast;
            internal Outcome best,stay,attack,defense;
        }
        internal readonly Candidate[] targets=new Candidate[MaxTargets];
        internal readonly Exposure[] hazards=new Exposure[MaxDanger];
        internal readonly Sequence[] choices;
        internal int targetCount,hazardCount;
        internal bool overflow;
        readonly bool[] touched=new bool[MaxDanger];
        readonly int[] opens=new int[MaxTargets],firsts=new int[MaxTargets];
        readonly Outcome[] winners=new Outcome[MaxTargets];
        internal JointHorizon(){
            var options=new System.Collections.Generic.List<Sequence>();
            foreach(int dir in new[]{0,-1,1}){
                options.Add(new Sequence{dir=dir});
                options.Add(new Sequence{dir=dir,press=Jump});
                options.Add(new Sequence{dir=dir,press=Jump|Down});
                if(dir!=0)foreach(int t in new[]{0,1,6,12})
                    options.Add(new Sequence{dir=dir,press=Dash,after=t});
            }
            choices=options.ToArray();
        }
        internal void Clear(){targetCount=hazardCount=0;overflow=false;}
        internal void Add(Candidate c){
            if(targetCount==targets.Length){overflow=true;return;}
            targets[targetCount++]=c;
        }
        internal void Add(Exposure h){
            if(hazardCount==hazards.Length){overflow=true;return;}
            hazards[hazardCount++]=h;
        }
        static bool Finite(float q){return !Single.IsNaN(q)&&!Single.IsInfinity(q);}
        bool Valid(Context s,MotionWorld world,int winner){
            if(overflow||targetCount<1||winner<0||winner>=targetCount||world==null||
                s.body.floor< -1||s.body.floor>=world.decks.Length||s.dynamics.walk<=0||
                s.dynamics.launch<=0||s.dynamics.air<=0||s.reach<=0||s.health<=0||
                s.landed<0||s.trials<s.landed||s.protectedSteps<0||
                !Finite(s.dynamics.walk+s.dynamics.launch+s.dynamics.air)||
                s.shield<0||s.body.height<=0||s.body.width<=0||s.dashSafety<0||s.attackDelay<0||
                !Finite(s.health+s.reach+s.shield+s.body.x+s.body.y+s.body.vy+s.body.height+s.body.width))return false;
            for(int i=0;i<targetCount;i++){
                var e=targets[i];
                if(!Finite(e.x+e.y+e.vx+e.vy+e.half+e.height+e.prior+e.gapX+e.gapY)||e.height<0||e.half<0)return false;
                for(int j=0;j<i;j++)if(targets[j].id==e.id)return false;
            }
            for(int i=0;i<hazardCount;i++){
                var h=hazards[i];
                if(!Finite(h.x+h.y+h.vx+h.vy+h.w+h.h+h.amount+h.ux+h.uy+h.rx+h.ry)||h.w<0||h.h<0||h.amount<0)return false;
            }
            return true;
        }
        static float Gap(Candidate unit, MotionWorld.Body b,int t,float reach,out bool facing){
            float dx=unit.x+unit.vx*t-b.x,dy=unit.y+unit.vy*t-b.y;
            facing=Math.Abs(dx)<=unit.half || dx*b.facing>0;
            float x=Math.Max(0,Math.Abs(dx)-unit.half-reach);
            float y=Math.Max(0,Math.Max(dy-b.height-.45f,-dy-unit.height-.65f));
            return x+2.35f*y;
        }
        static bool Prefer(Outcome a,Outcome b){
            if(a.lethal!=b.lethal)return !a.lethal;
            if(a.unpriced!=b.unpriced)return !a.unpriced;
            if(a.unpriced&&a.loss!=b.loss)return a.loss<b.loss;
            if(a.score!=b.score)return a.score<b.score;
            if(a.risk!=b.risk)return a.risk<b.risk;
            if(a.first!=b.first)return a.first<b.first;
            return a.path<b.path;
        }
        static bool Safer(Outcome a,Outcome b){
            if(a.lethal!=b.lethal)return !a.lethal;
            if(a.risk!=b.risk)return a.risk<b.risk;
            return Prefer(a,b);
        }
        internal static float Depletion(float health,float shield,float harm){
            float raw=Math.Max(0,harm-shield);
            if(raw>=health)return Future+Horizon;
            // More exposed health is more costly. Shield and HP remain separate.
            return Future*raw/Math.Max(1,health);
        }
        internal static float Conversion(int trials,int landed){
            // One pseudo miss. This is a conservative proxy, not a causal probability.
            return landed==0?0:landed/(trials+1f);
        }
        static bool Beats(Outcome a,Outcome b){
            if(a.lethal!=b.lethal)return !a.lethal;
            if(a.unpriced!=b.unpriced)return !a.unpriced;
            if(a.unpriced&&a.loss!=b.loss)return a.loss<b.loss;
            return a.score<b.score;
        }
        int Pass(Context s,MotionWorld world,int incumbent,float scale,ref Result r,bool store){
            float conversion=Conversion(s.trials,s.landed);
            for(int i=0;i<targetCount;i++)winners[i].path=-1;
            var offense=new Outcome{path=-1};var survival=new Outcome{path=-1};
            for(int option=0;option<choices.Length;option++){
                Sequence seq=choices[option];
                if(!seq.Possible(s,world))continue;
                var b=s.body;
                Array.Clear(touched,0,hazardCount);
                Array.Clear(opens,0,targetCount);
                for(int j=0;j<targetCount;j++)firsts[j]=Horizon+1;
                int segments=0;float damage=0;bool spent=false;
                int until=s.protectedSteps;
                for(int t=1;t<=Horizon;t++){
                    int mask=seq.Keys(t-1);
                    if((mask&Dash)!=0&&(b.facing!=seq.dir||!b.canDash))mask&=~Dash;
                    world.Step(ref b,s.dynamics,mask,scale);
                    if(b.boosted){until=Math.Max(until,t+s.dashSafety-1);spent=true;}
                    if(b.ceiling||b.wall||world.Exposed(b)||(b.floor>=0&&world.decks[b.floor].harm))segments++;
                    if(t>until)for(int k=0;k<hazardCount;k++){
                        if(touched[k]||!hazards[k].Contains(b,t))continue;
                        touched[k]=true;
                        damage+=hazards[k].amount;
                    }
                    if(t<=s.attackDelay||b.dashLeft>0)continue;
                    for(int j=0;j<targetCount;j++){
                        var e=targets[j];bool forward;
                        if(e.hidden||Gap(e,b,t,s.reach,out forward)>0||!forward)continue;
                        if(opens[j]==0)firsts[j]=t;
                        opens[j]++;
                    }
                }
                r.calls++;
                float loss=Depletion(s.health,s.shield,damage);
                for(int j=0;j<targetCount;j++){
                    var unit=targets[j];bool forward;
                    float gap=Gap(unit,b,Horizon,s.reach,out forward);
                    float remaining=Math.Min(Future,gap/s.dynamics.walk+(forward?0:1)+b.dashLeft);
                    // Existing tactical priorities are common to all options for an actor.
                    float prior=(unit.prior-unit.gapX-2.35f*unit.gapY)/s.dynamics.walk;
                    float effort=Horizon-opens[j]+remaining+segments;
                    float offenseOnly=effort+prior;
                    float budget=spent?s.dashSafety:0;
                    bool unpriced=loss>0&&(conversion==0||opens[j]==0);
                    float price=unpriced?loss:(loss>0?loss/conversion:0);
                    var actual=new Outcome{path=option,actor=j,first=firsts[j],window=opens[j],
                        floor=b.floor,clipped=segments,remaining=remaining,risk=damage,loss=loss,
                        lethal=damage>=s.health+s.shield,finishX=b.x,finishY=b.y,attackOnly=offenseOnly,
                        progress=effort,unpriced=unpriced,score=offenseOnly+price+budget};
                    if(winners[j].path<0||Prefer(actual,winners[j]))winners[j]=actual;
                    if(offense.path<0||actual.attackOnly<offense.attackOnly||
                      (actual.attackOnly==offense.attackOnly&&j==incumbent&&offense.actor!=incumbent))offense=actual;
                    if(j==incumbent&&(survival.path<0||Safer(actual,survival)))survival=actual;
                }
            }
            int best=incumbent;
            for(int j=0;j<targetCount;j++)if(j!=incumbent&&winners[j].path>=0&&
                Beats(winners[j],winners[best]))best=j;
            // Equal value between different actors is not a reason to overturn the controller.
            for(int j=0;j<targetCount;j++)if(j!=best&&!Beats(winners[best],winners[j])&&!Beats(winners[j],winners[best])){
                best=incumbent;break;
            }
            if(store){r.best=winners[best];r.stay=winners[incumbent];r.attack=offense;r.defense=survival;}
            return best;
        }
        internal Result Propose(Context s,MotionWorld world,int incumbent){
            var r=new Result{baseIndex=incumbent,selected=incumbent};
            if(!Valid(s,world,incumbent))return r;
            r.nominal=Pass(s,world,incumbent,1,ref r,true);
            r.slow=Pass(s,world,incumbent,.96f,ref r,false);
            r.fast=Pass(s,world,incumbent,1.04f,ref r,false);
            r.unanimous=r.nominal==r.slow&&r.nominal==r.fast;
            r.valid=r.best.path>=0&&Finite(r.best.score)&&Finite(r.stay.score);
            if(r.valid&&r.unanimous&&!r.best.unpriced&&r.best.risk<=r.stay.risk&&r.best.clipped<=r.stay.clipped&&
                !targets[r.nominal].hidden&&!r.best.lethal)r.selected=r.nominal;
            return r;
        }
    }
}
