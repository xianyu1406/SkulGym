using System;
using System.Collections.Generic;

namespace SkulGym {
    // A completed response is relative to facing at the issued input.
    // It is never inferred from immunity, character names or a later landing.
    internal sealed class DashResponse {
        internal const int Capacity=5,Limit=60;
        internal sealed class Path {
            internal readonly float[] offset;
            internal readonly int hold,air,count;
            internal readonly int[] times;
            internal Path(float[] xs,int suspended,int flights,int[] used) {
                offset=xs;hold=suspended;air=flights;count=used.Length;times=used;
            }
        }
        internal struct Observation {
            internal MotorFrame frame;
            internal bool action;
            internal float hurt;
            internal int geometry;
        }
        internal sealed class Sample {
            internal int start,through,hold;
            internal float[] position;
        }
        sealed class Bucket {
            readonly List<Sample> data=new List<Sample>(Capacity);
            readonly float[] tmp=new float[Capacity];
            readonly int[] durations=new int[Capacity],stops=new int[Capacity];
            internal Path Current,Before;
            internal int Last=-1;
            internal void Add(Sample item){
                if(item.through<=Last)throw new ArgumentException("Non-sequential observation");
                Before=Current;Last=item.through;
                if(data.Count==Capacity)data.RemoveAt(0);
                data.Add(item);Current=null;
                if(data.Count<2)return;
                int m=data.Count;
                for(int j=0;j<m;j++)durations[j]=data[j].position.Length;
                Array.Sort(durations,0,m);
                int n=durations[m/2],s=0,a=0;
                for(int i=0;i<m;i++)if(data[i].position.Length==n){
                    s++;int v=data[i].hold;
                    if(v>0&&v<=n)stops[a++]=v;
                }
                if(s<2||a==0)return;
                Array.Sort(stops,0,a);
                var trace=new float[n];var times=new int[s];
                for(int k=0;k<n;k++){
                    int j=0;
                    for(int i=0;i<m;i++)if(data[i].position.Length==n){
                        times[j]=data[i].start;tmp[j++]=data[i].position[k];
                    }
                    Array.Sort(tmp,0,s);trace[k]=tmp[s/2];
                }
                Current=new Path(trace,stops[a/2],a,times);
            }
        }
        readonly Dictionary<string,Bucket> storage=new Dictionary<string,Bucket>(StringComparer.Ordinal);
        readonly float[] series=new float[Limit];
        Observation previous,origin;
        bool paired,active,holding,landed;
        int length,frozen,side;
        internal int Accepted{get;private set;}
        internal int Duration{get{return active?length:0;}}
        internal int Direction{get{return active?side:0;}}
        internal void Reset(){storage.Clear();paired=false;active=false;Accepted=0;}
        static bool Finite(float v){return !Single.IsNaN(v)&&!Single.IsInfinity(v);}
        static bool Valid(Observation s){
            return s.frame.valid && !String.IsNullOrEmpty(s.frame.form) && Finite(s.frame.x)&&
                   Finite(s.frame.y)&&Finite(s.frame.vy)&&Finite(s.hurt);
        }
        internal Path Forecast(string form,int at) {
            Bucket group;
            if(form==null||!storage.TryGetValue(form,out group))return null;
            if(at<group.Last)throw new InvalidOperationException("Noncausal forecast");
            return at==group.Last?group.Before:group.Current;
        }
        internal bool Store(string form,int start,int through,int hold,float[] positions){
            if(String.IsNullOrEmpty(form)||positions==null||positions.Length<5||positions.Length>Limit||
               start<0||through<=start+positions.Length||hold<0||hold>positions.Length)return false;
            float last=0;
            for(int i=0;i<positions.Length;i++){
                float v=positions[i];
                if(!Finite(v)||v-last<-.05f||v-last>1.1f)return false;
                last=v;
            }
            if(last<=1f||last>=7f)return false;
            Bucket bucket;
            if(!storage.TryGetValue(form,out bucket))storage.Add(form,bucket=new Bucket());
            bucket.Add(new Sample{start=start,through=through,hold=hold,position=(float[])positions.Clone()});
            Accepted++;return true;
        }
        // The observation is taken before the new decision. The historical state
        // can only change at the end of a previously issued action.
        internal Sample Observe(Observation state,int mask) {
            var last=previous;
            previous=state;
            bool ok=paired&&Valid(state)&&state.frame.tick==last.frame.tick+1&&
                last.frame.room==state.frame.room&&last.geometry==state.geometry&&
                last.frame.form==state.frame.form&&mask==state.frame.held;
            paired=Valid(state);
            if(!ok){active=false;return null;}
            var f=state.frame;
            if((mask&~35)!=0||f.wall||f.ceiling||state.hurt!=last.hurt){active=false;return null;}
            if(!active&&(mask&32)!=0&&(last.frame.held&32)==0&&last.frame.ready&&
               !last.frame.dashing&&!last.action&&state.action&&Math.Abs(last.frame.heading)==1){
                origin=last;active=true;side=last.frame.heading;
                length=frozen=0;holding=!last.frame.ground;landed=last.frame.ground;
            }
            if(!active)return null;
            if((length>0&&(mask&32)!=0&&(last.frame.held&32)==0)||length==Limit){
                active=false;return null;
            }
            landed|=f.ground;
            if(!state.action){
                active=false;
                if(length<5)return null;
                float[] xs=new float[length];Array.Copy(series,xs,length);
                int h=landed?0:frozen;
                if(!Store(f.form,origin.frame.tick,f.tick,h,xs))return null;
                return new Sample{start=origin.frame.tick,through=f.tick,hold=h,position=xs};
            }
            if(holding&&(f.ground||Math.Abs(f.y-last.frame.y)>.005f||Math.Abs(f.vy)>.05f/60f))holding=false;
            if(holding)frozen++;
            series[length++]=side*(f.x-origin.frame.x);
            return null;
        }
    }
}
