using System;
using System.Collections.Generic;

namespace SkulGym {
    // Only the adapter needs to know which game supplied a frame. Positions
    // use the foot of the collider. Rates use distance per control interval.
    internal struct MotorFrame {
        internal int tick, room, held, heading, surface, air;
        internal string form;
        internal float x,y,vx,vy,width,height;
        internal bool valid,ground,ceiling,wall,dashing,ready;
    }

    internal sealed class MotionFeedback {
        // Keep a short history: a new effect can change speed within a form.
        // There is no identity lookup in the policy or shaft-specific tuning.
        sealed class Track {
            readonly float[] ring,sorted;
            int cursor,count;
            readonly float prior;
            internal Track(float initial,int capacity){
                ring=new float[capacity];sorted=new float[capacity];prior=initial;
            }
            internal int Count {get {return count;}}
            internal float Value {get {
                if(count==0)return prior;
                float m=sorted[count/2];
                return count<3?(m*count+prior*(3-count))/3:m;
            }}
            internal void Add(float x){
                if(count==ring.Length){
                    int j=0;
                    while(j<count&&sorted[j]!=ring[cursor])j++;
                    if(j>=count)throw new InvalidOperationException("motion calibration sample");
                    Array.Copy(sorted,j+1,sorted,j,count-1-j);
                    count--;
                }
                int i=count;
                while(i>0 && sorted[i-1]>x){sorted[i]=sorted[i-1];i--;}
                sorted[i]=x;count++;ring[cursor]=x;cursor=(cursor+1)%ring.Length;
            }
        }
        // Input can be read without producing motion (locks, wall contact,
        // hit stop, movement dominated by another action). Keep this apart
        // from the free-motion speed so waiting cannot teach a slower walk.
        sealed class Response {
            double weight=2,total=2;
            double decayLoss,commandLoss;
            internal void Note(float carry,float command,float actual){
                // Exponentially weighted absolute errors, not fitted using
                // the transition currently being scored.
                decayLoss=.94*decayLoss+Math.Min(.2,Math.Abs(carry-actual));
                commandLoss=.94*commandLoss+Math.Min(.2,Math.Abs(command-actual));
            }
            internal float Continuity {get{
                double margin=(commandLoss-decayLoss)/.045;
                return (float)(1/(1+Math.Exp(-margin)));
            }}
            internal void Add(float fraction){
                weight=weight*.96+1;total=total*.96+Math.Max(0,Math.Min(1,fraction));
            }
            internal float Mean {get{return (float)(total/weight);}}
        }
        sealed class Profile {
            internal readonly Response[] move=new Response[16];
            internal Profile(){for(int i=0;i<move.Length;i++)move[i]=new Response();}

            internal readonly Track stride=new Track(5f/60f,19),flight=new Track(5f/60f,19);
            internal readonly Track lift=new Track(14.1421f/60f,9),gravity=new Track(40f/3600f,19);
            internal readonly Track sink=new Track(6f/60f,7);
            internal readonly Track span=new Track(14,5),run=new Track(2.75f,5);
        }
        readonly Dictionary<string,Profile> seen=new Dictionary<string,Profile>();
        MotorFrame previous;
        bool paired;
        int dashSteps,side;
        float progress;
        Profile current;
        internal const int Left=1,Right=2,Down=8,Jump=16,Dash=32;
        internal struct Dynamics {
            internal float walk,air,launch,g,drop,reach;
            internal int duration,observedDash,strides,leaps;
            internal float[] measuredX;
            internal int suspend;
            internal void Calibrate(float[] points,int hold){
                if(points==null||points.Length<5||points.Length>60||hold<=0||hold>points.Length)
                    throw new ArgumentException("invalid dash response");
                float last=0;
                foreach(float x in points){
                    if(Single.IsInfinity(x)||Single.IsNaN(x)||x-last<-.051f||x-last>1.101f)
                        throw new ArgumentException("invalid displacement");
                    last=x;
                }
                if(last<=1||last>=7)throw new ArgumentException("invalid total displacement");
                measuredX=points;suspend=hold;duration=points.Length;reach=last;
            }
            internal static Dynamics Default {get{
                return new Dynamics{walk=5f/60,air=5f/60,launch=14.1421f/60,g=40f/3600,drop=6f/60,reach=2.75f,duration=14};
            }}
        }
        internal static int Sign(int key){return (key&3)==Right?1:(key&3)==Left?-1:0;}
        static int Group(MotorFrame c,int mask){
            return (Math.Abs(c.vx)<.15f/60?1:0)|(Sign(mask)==Sign(c.held)?2:0)|
                (c.wall?4:0)|(Sign(mask)*c.vx<-.015f?8:0);
        }
        internal float ResponseGain(MotorFrame c,int mask){
            return current==null||Sign(mask)==0?1:current.move[Group(c,mask)].Mean;
        }
        internal float ForecastX(MotorFrame c,int mask){
            int dir=Sign(mask);
            if(current==null||dir==0)return 0;
            var d=Estimate();var response=current.move[Group(c,mask)];
            float commanded=dir*response.Mean*(c.ground?d.walk:d.air);
            float prior=Math.Max(-.18f,Math.Min(.18f,c.vx));
            return commanded+(prior-commanded)*response.Continuity;
        }
        internal Dynamics Estimate(){
            var p=current;
            if(p==null)return Dynamics.Default;
            return new Dynamics{
                walk=p.stride.Value,air=p.flight.Count>=3?p.flight.Value:p.stride.Value,
                launch=p.lift.Value,g=p.gravity.Value,drop=p.sink.Value,
                duration=(int)Math.Round(p.span.Value),reach=p.run.Value,observedDash=p.run.Count,
                strides=p.stride.Count,leaps=p.lift.Count
            };
        }
        internal void Reset(){seen.Clear();paired=false;current=null;dashSteps=0;}
        // Call before selecting tick t. The mask belongs to t-1 and must
        // have been observed by the engine, including higher level overrides.
        internal void Observe(MotorFrame now,int finalMask){
            var old=previous;previous=now;
            bool pair=paired&&old.valid&&now.valid&&old.tick+1==now.tick&&old.room==now.room&&
                old.form==now.form&&now.held==finalMask&&Math.Abs(old.width-now.width)<.03f&&
                Math.Abs(old.height-now.height)<.04f;
            paired=now.valid;
            if(!now.valid||String.IsNullOrEmpty(now.form)){dashSteps=0;current=null;return;}
            if(!seen.TryGetValue(now.form,out current))seen.Add(now.form,current=new Profile());
            if(!pair){dashSteps=0;return;}
            float dx=now.x-old.x,dy=now.y-old.y;
            if(!(Math.Abs(dx)<1.1f&&Math.Abs(dy)<.95f)){dashSteps=0;return;}
            if((finalMask&Dash)!=0&&!old.dashing&&old.ready&&now.dashing){
                side=Sign(old.held);if(side==0)side=old.heading;
                dashSteps=1;progress=0;
            }
            if(dashSteps>0){
                progress+=side*dx;
                if(now.wall||now.ceiling||side*dx<-.05f||dashSteps>32)dashSteps=0;
                else if(now.dashing)dashSteps++;
                else{
                    int duration=dashSteps-1;
                    if(duration>=5&&duration<=30&&progress>1f&&progress<7){
                        current.span.Add(duration);current.run.Add(progress);
                    }
                    dashSteps=0;
                }
                return;
            }
            if((finalMask&~(3|Down|Jump))==0&&Sign(finalMask)!=0&&!old.dashing&&!now.dashing){
                var d=Estimate();
                var response=current.move[Group(old,finalMask)];
                float predicted=Sign(finalMask)*(old.ground?d.walk:d.air);
                response.Note(Math.Max(-.18f,Math.Min(.18f,old.vx)),predicted*response.Mean,dx);
                response.Add(dx/predicted);
            }
            if(((finalMask|old.held)&~(3|Down|Jump))!=0||old.dashing||now.dashing||now.ceiling||old.ceiling)return;
            int direction=Sign(finalMask);
            float speed=direction*dx;
            if(!old.wall&&!now.wall&&speed>2.25f/60&&speed<10.5f/60){
                if(old.ground&&now.ground)current.stride.Add(speed);
                else if(!old.ground&&!now.ground)current.flight.Add(speed);
            }
            if(now.ground||Math.Abs(dy-now.vy)>.008f)return;
            bool jump=(finalMask&Jump)!=0&&(old.held&Jump)==0;
            if(jump){
                if((finalMask&Down)!=0 && old.ground && dy<-.04f&&dy>-.26f)
                    current.sink.Add(-dy-current.gravity.Value);
                else if(dy>.16f&&dy<.32f)current.lift.Add(dy+current.gravity.Value);
            }else if(!old.ground){
                float fall=old.vy-now.vy;
                if(fall>.004f&&fall<.022f)current.gravity.Add(fall);
            }
        }
    }
}
