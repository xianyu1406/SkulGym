using System;
using System.IO;
using SkulGym;
using P=SkulGym.AirCourse;
using Watch=System.Diagnostics.Stopwatch;

internal static partial class AirProbe {
    static void Summary(BinaryWriter w,P.Observation state,P.Report report,int level,long time){
        w.Write(level);w.Write(time);w.Write(Watch.Frequency);
        w.Write(report.options.Count);w.Write(report.simulations);w.Write(report.groundWork);
        w.Write(report.eligible);w.Write(report.ordered.Count);w.Write(report.checks);w.Write(report.limited);
        w.Write(report.selected==null?-1:report.selected.id);
        foreach(var v in report.options){
            w.Write(v.id);w.Write(v.plan.aim.style);w.Write(v.plan.aim.x);w.Write(v.plan.jump);w.Write(v.plan.dash);
            w.Write(v.first);w.Write(v.time);w.Write(v.support);w.Write(v.roof);w.Write(v.wall);w.Write(v.exposure);w.Write(v.warning);
            w.Write(v.jump);w.Write(v.dash);w.Write(v.unsafeFloor);w.Write(v.spring);w.Write(v.belowMargin);w.Write(v.dashAtContact);
            w.Write(P.Viable(v,state.known));w.Write(v.checkedRoute);w.Write(v.complete);w.Write(v.limited);
            w.Write(v.visits);w.Write(v.depth);w.Write(v.baseCost);w.Write(v.bound);w.Write(v.complete?v.score:-1f);
            w.Write(v.landed.x);w.Write(v.landed.y);
        }
        if(report.selected!=null){
            var chosen=report.selected;
            for(int k=0;k<chosen.time;k++){
                w.Write(chosen.motion[k]);w.Write(chosen.px[k]);w.Write(chosen.py[k]);
            }
        }
    }
    static partial void Additional(Query q,BinaryWriter w){
        var observed=new P.Observation{world=q.now.scene.world,links=q.now.scene.links,body=MotionWorld.From(q.now.pose),incoming=q.direction,
           model=q.now.movement,warnings=q.danger,original=q.target,goal=q.goal,held=q.now.pose.held,
           originalX=q.aim,goalX=q.gx,jump=q.jump,dash=q.dash,known=q.known};
        Need(q.now.pose.held>=0&&q.now.sent<=2,"current action");
        // The prior window is only used for identity checks on the next recorded observation.
        P.Report[] reports=new P.Report[2];
        int[] lengths={0,1,3,P.Period};
        w.Write(lengths.Length);
        for(int i=0;i<lengths.Length;i++){
            int n=lengths[(q.tick+i)%lengths.Length];
            observed.preserve=n;
            long t=Watch.GetTimestamp();
            P.Report v=P.Evaluate(observed,P.Full);
            long elapsed=Watch.GetTimestamp()-t;
            if(v.selected!=null){
                int safe=Math.Min(n,v.selected.time);
                for(int j=0;j<safe;j++)
                    Need(v.selected.motion[j]==observed.incoming,"altered protected prefix");
            }
            if(n==0||n==1)reports[n]=v;
            w.Write(n);
            Summary(w,observed,v,P.Full,elapsed);
        }
        observed.preserve=0;
        ObserveSuffix(q,w,observed,reports[0],reports[1]);
    }
}
