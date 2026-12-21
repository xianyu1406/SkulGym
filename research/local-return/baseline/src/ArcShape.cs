using System;
using System.Collections.Generic;
namespace SkulGym {
    // Features in physical units relative to an attempted transition. Excludes
    // level names, indices, absolute position, seed, difficulty and room identity.
    internal sealed partial class Walk {
        internal static float Part(float x){return Math.Max(0,Math.Min(1,x));}
        internal static float Overlap1(float a,float b,float l,float r){return Math.Max(0,Math.Min(b,r)-Math.Max(a,l));}
        internal float[] Arc(State s,Hop q,float speed){
            var a=q.a;var b=q.b;
            float delta=b.y-a.y,gap=Math.Max(0,Math.Max(b.l-a.r,a.l-b.r));
            float x=q.from,y=a.y,u=q.to,w=Math.Max(.19f,s.halfWidth),h=Math.Max(.51f,s.bodyHeight);
            float l=Math.Min(x,u),r=Math.Max(x,u),span=r-l;
            int sign=u>=x?1:-1;
            float left=a.l,right=a.r;
            float clear=7,ledge=7,wall=0,across=0,low=0,stack=0,landing=7,open=0;
            float takeoffHazard=0,arrivalHazard=0,pathHazard=0,nearHazard=12;
            float horizontal=0,gaps=0,support=0,offset=0,soft=0,detour=0;
            float width=span+2*w;
            float side=sign<0?left-w:right+w;
            foreach(var f in floors){
                if(f==a||f==b)continue;
                float rise=f.y-a.y;
                if(rise<Math.Min(-2,delta-.55f))continue;
                float cover=Overlap1(l-w,r+w,f.l,f.r)/width;
                if(cover>0 && rise<5.4f){
                    if(f.thin)soft+=cover;
                    else {
                        stack+=cover;
                        if(rise>.04f){across+=cover;low=Math.Max(low,cover*Part(1-(rise-h)/4.8f));}
                        if(rise<.11f&&rise>delta)detour+=cover;
                        if(f.Gap(x)<w&&rise>h-.16f)clear=Math.Min(clear,rise-h);
                        if(f.Gap(u)<w&&rise>delta+h-.16f)landing=Math.Min(landing,rise-delta-h);
                    }
                }
                if(f.thin)continue;
                if(f.Gap(side)<w)ledge=Math.Min(ledge,Math.Abs(rise-h*.5f));
                if(f.Gap(side)<w && rise>0 && rise<h+.69f)wall=Math.Max(wall,rise);
                if(f.Gap(side)<w && rise<0 && rise>delta)offset=Math.Max(offset,rise-delta);
            }
            foreach(var line in blocks){
                if(line[3]!=-1)continue;
                if(line[2]<=y+.19f || line[2]>y+h+5.28f)continue;
                float a0=Overlap1(l-w,r+w,line[0],line[1])/width;
                if(a0<=0)continue;
                if(x+w>line[0]&&x-w<line[1])clear=Math.Min(clear,line[2]-y-h);
                if(u+w>line[0]&&u-w<line[1])landing=Math.Min(landing,line[2]-b.y-h);
                open=Math.Max(open,a0);
            }
            if(spikes!=null)for(int i=0;i<spikes.Length;i+=4){
                float xmin=spikes[i],ymin=spikes[i+1],xmax=spikes[i+2],ymax=spikes[i+3];
                float ox=Overlap1(l-w,r+w,xmin,xmax)/width;
                float mx=Math.Max(0,Math.Max(l-w-xmax,xmin-r-w));
                float my=Math.Max(0,Math.Max(Math.Min(y,b.y)-ymax,ymin-Math.Max(y,b.y)-h));
                nearHazard=Math.Min(nearHazard,mx+my);
                if(ox<=0)continue;
                if(x+w>xmin&&x-w<xmax&&a.y+h>ymin&&a.y<ymax)takeoffHazard=1;
                if(u+w>xmin&&u-w<xmax&&b.y+h>ymin&&b.y<ymax)arrivalHazard=1;
                pathHazard+=ox*Part(1-my/5.25f);
            }
            // Ballistic envelope for jumps and drops sampled without collisions.
            // This is a feature, never a claim of reachability.
            speed=Math.Min(8,Math.Max(3.6f,speed));
            float vy=q.op==1?14.142f:q.op==4?23.47f:0;
            float discriminant=vy*vy-80*delta;
            float seconds=(float)((vy+Math.Sqrt(Math.Max(0,discriminant)))/40);
            horizontal=span-speed*seconds;
            gaps=gap-speed*seconds;
            support=Math.Min(4,Math.Min(u-b.l,b.r-u));
            return new float[]{
                q.op==1?1:0,q.op==2?1:0,q.op==3?1:0,q.op==4?1:0,
                a.thin?1:0,b.thin?1:0,a.pad?1:0,b.pad?1:0,a.harm?1:0,b.harm?1:0,
                Math.Min(12,a.r-a.l),Math.Min(12,b.r-b.l),Math.Max(-12,delta),Math.Min(12,Math.Abs(delta)),gap,span,
                w,h,speed,s.category=="Power"?1:0,s.category=="Speed"?1:0,
                Part(Overlap1(a.l,a.r,b.l,b.r)/Math.Max(.1f,a.r-a.l)),Math.Min(5,Math.Min(x-a.l,a.r-x)),support,
                clear,landing,open,stack,across,low,ledge,wall,offset,soft,detour,
                takeoffHazard,arrivalHazard,pathHazard,nearHazard,seconds,
                Math.Min(12,Math.Max(-12,horizontal)),Math.Min(12,Math.Max(-12,gaps)),discriminant<0?1:0
            };
        }
    }
}
