using System;
using System.Collections.Generic;

namespace SkulGym {
    // Episode-local, action-conditioned motion. No game classes or global model state.
    internal sealed class ActionFootprint {
        internal const int Horizon=8;
        internal const int Minimum=2;
        internal const int ChangeKey=512;
        internal const int AllInputs=262143;
        internal struct Body {
            public int tick,room,version,facing,held,sampled;
            public float x,half;
            public string current;
            public bool ready,ground;
            public bool Valid {
                get { return ready && !String.IsNullOrEmpty(current) && Finite(x) && Finite(half) && half>0; }
            }
        }
        internal struct Sample {
            public int tick;
            public bool ground;
            public float relative,half;
        }
        internal struct Estimate {
            public int n,miss,ground,last;
            public float dx;
            public bool overlap,warning;
        }
        internal struct Result {
            public int status,tick;
            public string role;
            public Sample sample;
        }
        readonly Dictionary<string,List<Sample>> memory=new Dictionary<string,List<Sample>>(StringComparer.Ordinal);
        readonly List<float> work=new List<float>();
        Body prior;
        bool pending;
        int previous=-1,last,changed;
        string arrival;
        static bool Finite(float f){return !Single.IsNaN(f)&&!Single.IsInfinity(f);}
        static bool Sign(int a){return a==1||a==-1;}
        static float Margin(float x,float left,float right){return Math.Min(x-left,right-x);}
        internal bool Rising(int buttons){
            return (buttons&ChangeKey)!=0 && (last&ChangeKey)==0;
        }
        internal void Reset(){
            pending=false;previous=-1;last=0;arrival=null;changed=-1;
            memory.Clear();work.Clear();
        }
        // Estimate before ingesting the current control. In particular a sample
        // ending at this tick is not yet available to this decision.
        internal Estimate Predict(Body now,string role,int direction,float left,float right){
            Estimate v=new Estimate();v.last=-1;
            if(!now.Valid||!Sign(now.facing)||String.IsNullOrEmpty(role)||!Finite(left)||!Finite(right)||left>right)
                return v;
            v.overlap=Margin(now.x,left,right)>=-now.half;
            List<Sample> group;
            if(!memory.TryGetValue(role,out group))return v;
            work.Clear();
            for(int i=0;i<group.Count;i++){
                Sample a=group[i];
                if(a.tick+Horizon>=now.tick)continue;
                float dx=a.relative*now.facing;
                work.Add(dx);v.last=a.tick;
                if(a.ground)v.ground++;
                if(Margin(now.x+dx,left,right)<-a.half)v.miss++;
            }
            v.n=work.Count;
            if(v.n<Minimum)return v;
            work.Sort();
            int j=v.n>>1;
            v.dx=(v.n&1)==1?work[j]:.5f*(work[j-1]+work[j]);
            v.warning=!now.ground&&Sign(direction)&&v.overlap&&3*v.miss>=2*v.n;
            return v;
        }
        // Results describe only a previously issued command. Its landing and
        // damage do not participate in learning its motion.
        internal Result Finish(Body now,int issued){
            Result result=new Result();
            bool started=Rising(issued);
            if(pending){
                result.tick=prior.tick;
                int age=now.tick-prior.tick;
                if(now.tick!=previous+1||age<1||age>Horizon||now.room!=prior.room||
                   now.version!=prior.version||!now.Valid||now.sampled!=AllInputs||now.held!=last){
                    result.status=-1;pending=false;
                }else{
                    if(arrival==null&&now.current!=prior.current){arrival=now.current;changed=age;}
                    if((arrival!=null&&arrival!=now.current)||(age>=3&&arrival==null)){
                        result.status=-2;pending=false;
                    }else if(age==Horizon){
                        pending=false;
                        if(changed<1||changed>3||arrival==null){result.status=-2;}
                        else{
                            Sample s=new Sample();
                            s.tick=prior.tick;s.ground=prior.ground;
                            s.half=now.half;s.relative=(now.x-prior.x)*prior.facing;
                            if(!Finite(s.relative))result.status=-3;
                            else{
                                List<Sample> list;
                                if(!memory.TryGetValue(arrival,out list)){
                                    list=new List<Sample>();memory.Add(arrival,list);
                                }
                                list.Add(s);result.status=1;result.role=arrival;result.sample=s;
                            }
                        }
                    }
                }
            }
            if(started){
                if(pending){result.status=-4;result.tick=prior.tick;}
                pending=now.Valid&&Sign(now.facing);
                prior=now;arrival=null;changed=-1;
            }
            last=issued;previous=now.tick;
            return result;
        }
    }
}
