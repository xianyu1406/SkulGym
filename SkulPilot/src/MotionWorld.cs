using System;
using System.Collections.Generic;

namespace SkulGym {
    // Predict an actor only. This does not step, edit, or replace the game.
    // x,y are the centre of the foot. vy is signed distance per interval.
    internal sealed partial class MotionWorld {
        internal struct Line {
            internal float low,high,cut;
            internal Line(float a,float b,float c){low=a;high=b;cut=c;}
        }
        internal struct Deck {
            internal float l,r,y;
            internal bool thin,pad,harm;
            internal Deck(float a,float b,float c,bool pass=false,bool spring=false,bool hurts=false){
                l=a;r=b;y=c;thin=pass;pad=spring;harm=hurts;
            }
            internal float Gap(float x){return Math.Max(0,Math.Max(l-x,x-r));}
            internal float Margin(float x){return Math.Min(x-l,r-x);}
            internal float Center(float x,float pad){
                pad=Math.Min((r-l)*.48f,pad);
                return Math.Max(l+pad,Math.Min(r-pad,x));
            }
        }
        internal struct Body {
            internal float x,y,vy,width,height;
            internal int facing,floor,airLeft,dashLeft,dashSide;
            internal bool canDash,wall,ceiling,launched,dropped,boosted;
            internal int ignore,extraAt;
            internal float[] extra;
        }
        internal readonly Deck[] decks;
        readonly Line[] walls,ceilings;
        readonly float[] hazards;

        // In the two counterfactuals the initial displacement is not a
        // persistent change to vertical velocity. Default remains unchanged.
        internal enum Descent {InitialSpeed, OffsetFromRest, OffsetWithCarry}
        readonly Descent descent;
        internal MotionWorld(Deck[] surfaces,float[] segments,float[] risks,Descent law=Descent.InitialSpeed){
            descent=law;
            if(surfaces==null || (segments!=null&&segments.Length%4!=0) || (risks!=null&&risks.Length%4!=0))
                throw new ArgumentException("geometry");
            decks=surfaces;hazards=risks??new float[0];
            var a=new List<Line>();var b=new List<Line>();
            if(segments!=null)for(int i=0;i<segments.Length;i+=4){
                var line=new Line(segments[i],segments[i+1],segments[i+2]);
                if(segments[i+3]==3)a.Add(line);
                if(segments[i+3]==-1)b.Add(line);
            }
            walls=a.ToArray();ceilings=b.ToArray();
        }
        internal static Body From(MotorFrame s){
            return new Body{x=s.x,y=s.y,vy=s.vy,width=s.width,height=s.height,
                floor=s.ground?s.surface:-1,airLeft=s.ground||s.air==0?1:0,
                facing=s.heading,canDash=s.ready,ignore=-1};
        }
        internal bool Exposed(Body a){
            for(int j=0;j<hazards.Length;j+=4){
                if(a.x+a.width>hazards[j]&&a.x-a.width<hazards[j+2]&&
                   a.y+a.height>hazards[j+1]&&a.y<hazards[j+3])return true;
            }
            return false;
        }
        // Clamp horizontal motion before integrating vertical motion. A wall
        // next to a step can block the body even when its centre would fit.
        internal void Step(ref Body a,MotionFeedback.Dynamics d,int mask,float xScale=1,float interval=1){
            // Model interval in units of the nominal logic step. This never
            // changes the simulated game's own time or operation ordering.
            if(!(interval>=0&&interval<100))throw new ArgumentOutOfRangeException("interval");
            if(Math.Abs(1f-interval)<1e-6f)interval=1f;
            int dir=MotionFeedback.Sign(mask);
            bool ground=a.floor>=0;
            float next=a.x,dy;
            a.wall=false;a.ceiling=false;a.launched=false;a.dropped=false;a.boosted=false;
            if((mask&MotionFeedback.Dash)!=0 && a.canDash && a.dashLeft==0 && a.facing!=0){
                a.dashLeft=d.duration;a.canDash=false;a.dashSide=a.facing;a.boosted=true;
            }
            if(a.dashLeft>0){
                // The first active frame follows the prior direction. Profile
                // width is calibrated only after an uninterrupted dash ends.
                float portion=2f*a.dashLeft/(d.duration*(d.duration+1));
                next+=a.dashSide*portion*d.reach*xScale;a.dashLeft--;a.vy=0;
            }else{
                if(dir!=0)a.facing=dir;
                next+=dir*(ground?d.walk:d.air)*xScale*interval;
                if((mask&MotionFeedback.Jump)!=0){
                    if((mask&MotionFeedback.Down)!=0 && ground && decks[a.floor].thin){
                        a.ignore=a.floor;a.dropped=true;
                        if(descent==Descent.InitialSpeed)a.vy=-d.drop;
                        else if(descent==Descent.OffsetFromRest)a.vy=0;
                    }else if(ground||a.airLeft>0){
                        if(!ground)a.airLeft--;
                        a.vy=d.launch;a.launched=true;
                    }
                }
            }
            if(next!=a.x)foreach(var line in walls){
                if(a.y>=line.high-.015f||a.y+a.height<=line.low+.015f)continue;
                if(next>a.x && a.x+a.width<=line.cut+.045f && next+a.width>line.cut-.018f){
                    next=Math.Max(a.x,line.cut-a.width-.018f);a.wall=true;
                }
                if(next<a.x && a.x-a.width>=line.cut-.045f && next-a.width<line.cut+.018f){
                    next=Math.Min(a.x,line.cut+a.width+.018f);a.wall=true;
                }
            }
            a.vy=Math.Max(-25f/60f,a.vy-d.g*interval);
            dy=a.vy*interval;
            if(a.dropped&&descent!=Descent.InitialSpeed)dy-=d.drop;
            if(a.launched||a.boosted||dy<=0)a.extra=null;
            if(a.extra!=null&&a.extraAt<a.extra.Length)dy+=a.extra[a.extraAt++];
            float nextY=a.y+dy;
            if(dy>0)foreach(var cap in ceilings){
                if(next+a.width<=cap.low+.012f||next-a.width>=cap.high-.012f)continue;
                if(a.y+a.height<=cap.cut+.022f && nextY+a.height>=cap.cut-.017f){
                    nextY=Math.Max(a.y,cap.cut-a.height-.025f);a.vy=0;a.ceiling=true;
                }
            }
            int land=-1;
            if(dy<=0){
                float top=float.NegativeInfinity;
                for(int j=0;j<decks.Length;j++){
                    var f=decks[j];
                    if(j==a.ignore||f.y>a.y+.018f||f.y<nextY-.006f)continue;
                    if(f.Gap(next)>Math.Max(.01f,a.width-.038f))continue;
                    if(f.y>top || f.y==top && land>=0&&f.Margin(next)>decks[land].Margin(next)){
                        top=f.y;land=j;
                    }
                }
                if(land>=0){nextY=top;a.vy=0;a.airLeft=1;}
            }
            if(a.ignore>=0 && (nextY<decks[a.ignore].y-.12f||land>=0))a.ignore=-1;
            a.floor=land;a.x=next;a.y=nextY;
        }
        internal int Corridors(Body b,float[] points){
            int n=1;points[0]=b.x;
            float left=float.NegativeInfinity,right=float.PositiveInfinity;
            foreach(var roof in ceilings){
                if(roof.cut<b.y+b.height-.02f||roof.cut>b.y+b.height+11)continue;
                if(roof.high<b.x-b.width||roof.low>b.x+b.width)continue;
                left=Math.Max(left,roof.low-b.width-.09f);
                right=Math.Min(right,roof.high+b.width+.09f);
            }
            if(b.x-left<3.5f)points[n++]=left;
            if(right-b.x<3.5f)points[n++]=right;
            return n;
        }
        // Check a grounded approach with horizontal body clearance. Unknown
        // ramps or transitions still have the original graph as a fallback.
        internal bool CanWalk(int floor,float x,float goal,float w,float h){
            var f=decks[floor];
            if(f.Gap(goal)>.025f||f.Gap(x)>w+.1f)return false;
            foreach(var line in walls){
                if(line.high<=f.y+.04f||line.low>=f.y+h-.02f)continue;
                if(line.cut>Math.Min(x,goal)-w+.025f&&line.cut<Math.Max(x,goal)+w-.025f){
                    if(Math.Abs(line.cut-x)<w+.05f && (goal-x)*(line.cut-x)<0)continue;
                    return false;
                }
            }
            foreach(var line in ceilings){
                if(line.cut<=f.y+.04f||line.cut>=f.y+h-.02f)continue;
                if(line.high>Math.Min(x,goal)-w+.025f && line.low<Math.Max(x,goal)+w-.025f)return false;
            }
            return true;
        }
    }
}
