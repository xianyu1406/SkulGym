using System;
namespace SkulGym {
    public sealed partial class State {
        public int impactPlans,impactSteps,burstDelay;
        public float untreated,remainingRisk;
    }
    internal static partial class Pilot {
        // Finite-horizon control when several waves are already telegraphed. Compare
        // stationary, walking, jumping, and delayed dash options in the same world frame.
        sealed class Volleys {
            const int N=22;
            struct Wave { public float x,y,w,h,weight; public int index,time; public float[] survival; }
            Wave[] byTime=new Wave[44];int n;
            float[] xs=new float[N+1],ys=new float[N+1];
            int duration;float reach;
            internal int plans,steps;
            internal void Reset(){plans=steps=0;}
            bool Read(State s){
                n=0;var z=s.triggers;
                if(z==null||s.triggerAxes==null||z.Length<12)return false;
                int earliest=N,last=0,large=0;
                for(int k=0;k<z.Length&&n<byTime.Length;k+=6){
                    float delay=z[k+1];
                    if(delay<-8||delay>N)continue;
                    float w=(z[k+4]-z[k+2])*.5f,h=(z[k+5]-z[k+3])*.5f;
                    if(w<.025f||h<.025f)continue;
                    float[] weights=Persistence.Match(s,k/6,w,h);
                    if(weights==null&&delay<-.5f)continue;
                    int offset=(int)Math.Round(delay);
                    int frame=Math.Max(1,offset+1);
                    if(frame>N)continue;
                    if(weights!=null&&offset<0){
                        int first=1-offset;
                        if(first>=weights.Length||weights[first]<.18f)continue;
                    }
                    if(Math.Max(w,h)>4)large++;
                    float x=z[k+2]+w-s.footX,y=z[k+3]+h-(s.footY+.5f*s.bodyHeight);
                    byTime[n++]=new Wave{x=x,y=y,w=w,h=h,time=frame,index=k/6,weight=1-.023f*frame,survival=weights};
                    byTime[n-1].time=offset;
                    earliest=Math.Min(earliest,frame);last=Math.Max(last,frame);
                }
                return large>=2&&last-earliest>=3;
            }
            float Sim(State s,int direction,bool jump,int at){
                float x=0,y=0,vy=jump?14.14f:s.vy;
                bool ground=s.grounded&&!jump;
                int facing=s.facing>0?1:-1;
                float risk=0;
                for(int f=1;f<=N;f++){
                    bool dash=f>=at&&f<at+duration;
                    if(!dash&&!ground){
                        vy=Math.Max(-24,vy-.667f);y+=vy/60;
                        if(s.ceiling&&y>0){vy=0;y=0;}
                        if(y<0&&s.grounded){y=0;vy=0;ground=true;}
                    }
                    if(dash)vy=0;
                    float speed=dash?reach*(1.81f-1.62f*(f-at)/Math.Max(1,duration-1))/duration:.08333f;
                    int dir=dash&&at==1?facing:direction;
                    if(!(s.wallRight&&dir==1||s.wallLeft&&dir==-1))x+=dir*speed;
                    xs[f]=x;ys[f]=y;
                }
                float half=s.halfWidth+.07f,high=.5f*s.bodyHeight+.08f;
                for(int i=0;i<n;i++){
                    Wave q=byTime[i];
                    int first=q.survival==null?1:Math.Max(0,1-q.time);
                    int end=q.survival==null?2:Math.Min(N-q.time+1,q.survival.Length);
                    float peak=0,integral=0;
                    for(int k=first;k<end;k++){
                        int f=q.time+k;
                        if(f<1||f>N||f>=at&&f<at+duration-1)continue;
                        float prob=q.survival==null?1:q.survival[k];
                        if(prob<.12f)continue;
                        float dx=q.x-xs[f],dy=q.y-ys[f];
                        if(Math.Abs(dx)>q.w+half||Math.Abs(dy)>q.h+high)continue;
                        if(!Footprint.Overlap(s.triggerAxes,q.index,dx,dy,half,high))continue;
                        if(q.survival!=null && f<=3 && direction==0&&!jump&&at>N)
                            s.sustainedWindow=Math.Max(s.sustainedWindow,prob);
                        peak=Math.Max(peak,prob);integral+=prob;
                    }
                    risk+=q.weight*(peak+.067f*(integral-peak));
                }
                if(jump)risk+=.065f;
                if(at<=N)risk+=.11f+.003f*(N-at);
                if(direction!=0)risk+=.016f;
                if(s.grounded&&!jump&&nav.Here(s.footX+x,s.footY,.55f)==null)risk+=.24f;
                return risk;
            }
            internal int Plan(State s,int target){
                if(s.invulnerability||s.evasion||s.blocked||s.dialogue||!Read(s))return -1;
                duration=steering.Duration(s);reach=steering.Reach(s);
                float baseRisk=Sim(s,0,false,N+1),best=baseRisk;
                int move=0,begin=N+1,way=0;
                bool hidden=target<0||s.enemies[target*13+12]!=0;
                if(baseRisk<.36f && !hidden)return -1;
                plans++;
                for(int j=0;j<=1;j++){
                    bool jump=j!=0;
                    if(jump&&(s.ceiling||!s.grounded&&s.airJumpCount>0))continue;
                    for(int d=-1;d<=1;d++){
                        for(int at=N+1;at>=1;at-=1){
                            if(at<=N && (!s.dashReady||d==0||at<3&&jump))break;
                            if(at==1&&d!=s.facing)continue;
                            float score=Sim(s,d,jump,at);
                            if(score>=best-.0001f)continue;
                            best=score;way=d;begin=at;
                            move=(d>0?R:d<0?L:0)|(jump?Jump:0)|(at==1?Dash:0);
                        }
                    }
                }
                s.untreated=baseRisk;s.remainingRisk=best;s.burstDelay=begin;
                if(move==0&&!hidden&&begin>N)return -1;
                if((move&Dash)!=0&&t-lastDodge<4)return -1;
                if((move&Jump)!=0&&t-lastJump<5)move&=~Jump;
                if((move&Dash)!=0)lastDodge=t;
                if((move&Jump)!=0)lastJump=t;
                Why=begin==1?"dash through volley":begin<=N?"time next dodge":way!=0?"step outside volley":"wait between strikes";
                if(move!=0)s.policyAction=Why;
                steps++;return move;
            }
        }
        static readonly Volleys volley=new Volleys();
    }
}
