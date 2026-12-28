using System;

namespace SkulGym {
    // Some supports supply an impulse in addition to the actor velocity.
    // Learn the residual in distance per control. Only past, verified
    // motion before any interruption can update a coefficient.
    internal sealed class ImpulseFeedback {
        internal readonly float[] residual=new float[36];
        readonly int[] used=new int[36];
        MotorFrame prior;bool pad;
        internal readonly LiftProfile profile=new LiftProfile();
        internal float[] History {get{return Count==0?null:residual;}}
        internal int Age {get;private set;}
        internal int Count {get{return used[0];}}
        internal ImpulseFeedback(){Age=-1;}
        internal void Observe(MotorFrame now,bool supported,int issued){
            bool pair=now.valid&&prior.valid&&now.tick==prior.tick+1&&prior.room==now.room&&
                        prior.form==now.form&&issued==now.held&&Math.Abs(now.height-prior.height)<.04f;
            if(now.tick<=prior.tick){
                profile.Clear();Array.Clear(residual,0,residual.Length);Array.Clear(used,0,used.Length);Age=-1;
            }
            if(!pair||now.ground||now.ceiling||now.dashing||now.vy<=0||(issued&~3)!=0){
                Age=-1;
            }else if(pad&&prior.ground){
                if(!prior.dashing&&!prior.ceiling)profile.Add(now.form,now.vy,now.y-prior.y);
                Age=0;
            }else if(Age>=0&&Age<residual.Length){
                float difference=now.y-prior.y-now.vy;
                if(difference<-.02f||difference>Math.Max(.18f,now.vy)){
                    Age=-1;
                }else{
                    int n=++used[Age];
                    residual[Age]+=(Math.Max(0,difference)-residual[Age])/Math.Min(n,9);
                    Age++;
                }
            }else Age=-1;
            prior=now;pad=supported;
        }
        internal void Apply(ref MotionWorld.Body b){
            if(Age>=0&&Age<residual.Length&&b.floor<0&&b.vy>0){
                b.extra=residual;b.extraAt=Age;
            }
        }
    }
}
