using System;
using System.Collections.Generic;
using UnityEngine;
namespace SkulGym {
    public sealed partial class State {public float[] orbSizes; public int defensePlans,defenseMoves; public float predictedLoss,selectedLoss;}
    internal sealed class EscapePlan {
        // Short horizon rollout under observed projectiles, current telegraphs and terrain.
        // This is kinematic prediction only; it never runs a speculative step of the game itself.
        const int L=1,R=2,J=16,D=32,N=22;
        struct Hazard {
            public float x,y,dx,dy,w,h,harm;
            public int start,end,id;public float[] shape;
        }
        static readonly int[] candidates={0,L,R,J,J|L,J|R,D|L,D|R};
        Hazard[] danger=new Hazard[80];
        int count,hold,token,last=-1000,lastBurst,room=-1;
        float delayCost,dashReach;int duration;
        internal int plans,moves;
        float[] xx=new float[N+1],yy=new float[N+1];
        public void Reset(){hold=token=0;last=lastBurst=-1000;plans=moves=0;room=-1;}
        void Add(float x,float y,float dx,float dy,float w,float h,float harm,int start,int end,float[] geometry=null,int index=0){
            if(count>=danger.Length || Math.Abs(x)>w+6+Math.Abs(dx)*N || Math.Abs(y)>h+6+Math.Abs(dy)*N)return;
            if(!Components.Clock){dx=dy=0;start=1;end=1;}
            danger[count++]=new Hazard{x=x,y=y,dx=dx,dy=dy,w=w,h=h,harm=harm,start=Math.Max(1,start),end=Math.Min(N,end),shape=geometry,id=index};
        }
        // Called only on the observer's private instance. Do not advance or
        // reset the defense controller's own state.
        internal bool Exposures(State s,JointHorizon collector){
            if(s.projectiles==null||s.projectiles.Length%6!=0||
               (s.projectiles.Length>0&&(s.orbSizes==null||s.orbSizes.Length*3<s.projectiles.Length)))return false;
            Build(s);
            if(count>=danger.Length)return false;
            for(int i=0;i<count;i++){
                Hazard a=danger[i];if(a.end<a.start)continue;
                var x=new JointHorizon.Exposure{x=a.x+s.footX,y=a.y+s.footY+.5f*s.bodyHeight,
                    vx=a.dx,vy=a.dy,w=a.w,h=a.h,amount=a.harm,start=a.start,end=a.end};
                int k=4*a.id;
                if(a.shape!=null&&k>=0&&k+3<a.shape.Length&&a.shape[k+2]>=.001f){
                    x.ux=a.shape[k];x.uy=a.shape[k+1];x.rx=a.shape[k+2];x.ry=a.shape[k+3];
                }
                collector.Add(x);
            }
            return !collector.overflow;
        }
        void Build(State s){
            count=0;float x=s.footX,y=s.footY+.5f*s.bodyHeight;
            var a=s.projectiles;
            for(int k=0;k<a.Length;k+=6){
                float w=s.orbSizes[k/3],h=s.orbSizes[k/3+1];
                float speed=Math.Abs(a[k+2])+Math.Abs(a[k+3]);
                if(a[k+5]<=0&&speed<.02f)continue;
                w=Math.Max(speed<.11f?.38f:.16f,Math.Min(w,1.65f));
                h=Math.Max(speed<.11f?.38f:.17f,Math.Min(h,1.65f));
                Add(a[k]+s.x-x,a[k+1]+s.y-y,a[k+2],a[k+3],w,h,Math.Max(5,Math.Min(34,a[k+5]+2)),1,N);
            }
            a=s.triggers;
            if(a!=null)for(int k=0;k<a.Length;k+=6){
                int i=(int)a[k]*13;float delay=a[k+1];
                if(delay<-.9f||delay>(Components.Clock?N:0))continue;
                float w=.5f*(a[k+4]-a[k+2]),h=.5f*(a[k+5]-a[k+3]);
                string kind=s.triggerKinds[k/6];
                int start=(int)Math.Max(1,delay);
                if(w>.08f&&h>.08f){
                    Add(a[k+2]+w-x,a[k+3]+h-y,s.enemies[i+2]/60,s.enemies[i+3]/60,w,h,13,start-1,start+(kind.Contains("Sweep")?6:2),s.triggerAxes,k/6);
                }else if(kind.Contains("Fire")){
                    float vx=s.enemies[i+6]*.32f;
                    Add(s.x+s.enemies[i]-x-vx*start,s.y+s.enemies[i+1]+s.enemies[i+9]*.55f-y,vx,0,.25f,.33f,6,start,N);
                }
            }
            a=s.sweeps;
            if(a!=null)for(int k=0;k<a.Length;k+=5){
                float w=(a[k+2]-a[k])*.5f,h=(a[k+3]-a[k+1])*.5f;
                if(k>=5&&a[k]==a[k-5]&&a[k+1]==a[k-4]&&a[k+2]==a[k-3])continue;
                Add(a[k]+w-x,a[k+1]+h-y,0,0,w,h,9,1,6,s.sweepAxes,k/5);
            }
        }
        float Cost(State s,Walk nav,int action,float goal,float threat,out int first){
            bool leap=(action&J)!=0, dash=(action&D)!=0;
            int d=(action&L)!=0?-1:(action&R)!=0?1:0;
            float x=0,y=0,vy=leap?14.14f:s.vy;
            bool on=s.grounded&&!leap;
            float top=s.footY,body=s.bodyHeight*.5f,half=s.halfWidth;
            for(int i=1;i<=N;i++){
                float step=d*(dash&&i<=15?(.08f+.015f*(15-i)):.0833f);
                if(dash&&i<=15)step*=dashReach/2.775f;
                if(d<0&&s.wallLeft||d>0&&s.wallRight)step=0;
                x+=step;
                if(!on && !dash){
                    vy=Math.Max(-24f,vy-.6666667f);y+=vy/60;
                    if(s.ceiling&&y>0){vy=0;y=0;}
                }
                xx[i]=x;yy[i]=y;
            }
            first=N+1;float score=0;
            for(int j=0;j<count;j++){
                Hazard a=danger[j];
                float w=a.w+half+.075f,h=a.h+body+.04f;
                for(int i=a.start;i<=a.end;i++){
                    if(dash&&i<=duration-1)continue;
                    if(Math.Abs(a.x+a.dx*i-xx[i])>w || Math.Abs(a.y+a.dy*i-yy[i])>h)continue;
                    if(!Footprint.Overlap(a.shape,a.id,a.x+a.dx*i-xx[i],a.y+a.dy*i-yy[i],half+.075f,body+.04f))continue;
                    first=Math.Min(first,i);
                    score+=a.harm*(1-.027f*i);break;
                }
            }
            if(action!=0){
                float penalty=leap?1.2f:dash?2.2f:.55f;
                if(dash&&d!=s.facing)penalty+=3.75f;
                if(dash&&s.shield>5)penalty+=1.25f;
                if(d!=0&&s.grounded && !leap){
                    Walk.Floor below=nav.Here(s.footX+x,top,.38f);
                    if(below==null)penalty+=dash?3.7f:1.75f;
                    if(below!=null&&below.harm)penalty+=5;
                }
                if(d!=0)penalty+=Math.Max(-.4f,(Math.Abs(goal-x)-Math.Abs(goal))*.35f);
                // Avoid moving away from the take-off point forever under sustained fire.
                if(d!=0&&goal*d<=0)penalty+=delayCost;
                if(leap&&d==0)penalty+=delayCost*.43f;
                score+=penalty;
            }
            return score;
        }
        public int Pick(State s,Walk nav,float goal,float threat,float opportunity){
            delayCost=opportunity;
            if(last>=s.frame || s.room!=room||s.frame-last>24){hold=0;lastBurst=-500;}
            room=s.room;last=s.frame;
            if(s.evasion||s.invulnerability)return -1;
            if(s.frame<hold)return token&(L|R);
            if(s.frame-lastBurst<5||s.projectileCount==0&&s.sweeps==null&&(s.triggers==null||s.triggers.Length==0))return -1;
            Build(s);
            if(count==0)return -1;
            int eta;
            dashReach=Pilot.DodgeReach(s);duration=Pilot.DodgeSpan(s);
            float standing=Cost(s,nav,0,goal,threat,out eta);
            if(standing<3.2f+delayCost*.42f || eta>14&&threat<.09f)return -1;
            plans++;
            float best=standing;int choice=0;
            foreach(int action in candidates){
                if(action==0)continue;
                bool jump=(action&J)!=0,burst=(action&D)!=0;
                if(burst&&(!s.dashReady||eta>13))continue;
                if(jump&&(!s.grounded&&s.airJumpCount>0||s.ceiling))continue;
                if(!burst&&s.actionType=="Skill"&&s.motionTime<.70f)continue;
                int contact;
                float score=Cost(s,nav,action,goal,threat,out contact);
                if(score<best){choice=action;best=score;}
            }
            s.predictedLoss=standing;s.selectedLoss=best;s.dodgeLead=eta;
            if(choice==0||standing-best<Math.Max(1.3f,standing*.14f))return -1;
            moves++;token=choice;lastBurst=s.frame;
            hold=s.frame+((choice&D)!=0?2:(choice&J)!=0?Math.Max(6,Math.Min(16,eta+2)):Math.Max(3,Math.Min(8,eta)));
            return choice;
        }
    }
    internal static partial class Pilot {
        static EscapePlan escapes=new EscapePlan();
        internal static float DodgeReach(State s){return steering.Reach(s);}
        internal static int DodgeSpan(State s){return steering.Duration(s);}
        static bool useEscape=Environment.GetEnvironmentVariable("PILOT_AVOID")!="reactive";
    }
}
