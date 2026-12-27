using System;

namespace SkulGym {
    // Conditional negative evidence. Only local to one live geometry,
    // motion profile and class of takeoff. Never deletes a graph edge.
    internal sealed partial class ReachEvidence {
        readonly float[] upper;
        readonly bool[] observed;
        readonly bool[][] doubt;
        int[] sizes;
        float height,width,g,jump;
        internal int Recorded {get;private set;}
        internal int Current {get;private set;}
        internal ReachEvidence(ContactPlanner.Link[][] graph){
            upper=new float[graph.Length];
            observed=new bool[graph.Length];
            sizes=new int[graph.Length];
            doubt=new bool[graph.Length][];
            for(int i=0;i<graph.Length;i++)doubt[i]=new bool[sizes[i]=graph[i].Length];
        }
        internal void CopyInto(ReachEvidence other){
            Array.Copy(upper,other.upper,upper.Length);
            Array.Copy(observed,other.observed,observed.Length);
            for(int i=0;i<doubt.Length;i++)Array.Copy(doubt[i],other.doubt[i],doubt[i].Length);
            other.height=height;other.width=width;other.g=g;other.jump=jump;
            other.Recorded=Recorded;other.Current=Current;
        }
        internal void Clear(){
            for(int i=0;i<observed.Length;i++){
                observed[i]=false;upper[i]=0;
                Array.Clear(doubt[i],0,sizes[i]);
            }
            Current=0;
        }
        internal void Bind(MotionWorld.Body b,MotionFeedback.Dynamics d){
            if(Math.Abs(b.width-width)>.055f||Math.Abs(b.height-height)>.08f||
               Math.Abs(d.g-g)>.001f||Math.Abs(d.launch-jump)>.009f){
                Clear();height=b.height;width=b.width;g=d.g;jump=d.launch;
            }
        }
        // A free-flight screen is biased toward trying the action. Sum
        // all remaining positive residuals. Spend the air jump at its
        // ideal time. Include one extra launch interval as uncertainty.
        internal static float Envelope(MotionWorld.Body b,MotionFeedback.Dynamics d){
            if(d.g<=0||b.vy<=0||d.launch<=0)return float.PositiveInfinity;
            double most=b.y+d.launch;
            for(int i=1;i<=100&&b.vy>i*d.g;i++)most+=b.vy-i*d.g;
            if(b.extra!=null)for(int i=b.extraAt;i<b.extra.Length;i++)most+=Math.Max(0,b.extra[i]);
            for(int i=1;i<=100&&d.launch>i*d.g;i++)most+=b.airLeft*(d.launch-i*d.g);
            return (float)most;
        }
        internal void Takeoff(int source,float optimistic){
            if(source<0||source>=upper.Length||float.IsNaN(optimistic))return;
            // A larger observed impulse reopens the corresponding actions.
            if(!observed[source]||optimistic>upper[source]+.06f){
                for(int i=0;i<sizes[source];i++)if(doubt[source][i]){Current--;doubt[source][i]=false;}
                upper[source]=optimistic;
            }
            observed[source]=true;
        }
        internal void Result(int src,int slot,float y,bool possible,bool completed){
            if(!completed||!observed[src]||slot<0||slot>=sizes[src])return;
            bool mark=!possible&&y>upper[src];
            if(doubt[src][slot]!=mark){
                Recorded+=mark?1:0;Current+=mark?1:-1;doubt[src][slot]=mark;
            }
        }
        internal bool Unlikely(int src,int slot){
            return slot>=0&&slot<sizes[src]&&doubt[src][slot];
        }
    }
}
