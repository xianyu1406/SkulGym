using System;

namespace SkulGym {
    // Planning only. All candidates get the same gain for a given observation.
    // No dependence on form, foe, encounter or map identity.
    internal sealed class PrioritySpan {
        internal enum Policy {Unchanged, Limited, Removed}
        readonly float[] costs=new float[JointHorizon.MaxTargets];
        internal float range,weight,largest,lowest;
        static float Bias(JointHorizon.Candidate a){
            return a.prior-a.gapX-2.35f*a.gapY;
        }
        internal void Measure(JointHorizon model,JointHorizon.Context context){
            if(model.targetCount==0||context.dynamics.walk<=0||model.overflow)
                throw new InvalidOperationException("incomplete priority range");
            largest=lowest=Bias(model.targets[0]);
            for(int i=1;i<model.targetCount;i++){
                float value=Bias(model.targets[i]);
                largest=Math.Max(largest,value);lowest=Math.Min(lowest,value);
            }
            range=(largest-lowest)/context.dynamics.walk;
            if(Single.IsInfinity(range)||Single.IsNaN(range))throw new InvalidOperationException("priority range");
            weight=JointHorizon.Horizon/(JointHorizon.Horizon+range);
        }
        internal JointHorizon.Result Evaluate(JointHorizon model,MotionWorld world,JointHorizon.Context context,int incumbent,Policy kind){
            if(kind==Policy.Unchanged)return model.Propose(context,world,incumbent);
            Measure(model,context);
            if(kind==Policy.Limited&&range==0)return model.Propose(context,world,incumbent);
            float factor=kind==Policy.Removed?0:weight;
            for(int i=0;i<model.targetCount;i++){
                var t=model.targets[i];costs[i]=t.prior;
                model.targets[i].prior=t.gapX+2.35f*t.gapY+factor*Bias(t);
            }
            try{return model.Propose(context,world,incumbent);}
            finally{
                for(int i=0;i<model.targetCount;i++)model.targets[i].prior=costs[i];
            }
        }
    }
}
