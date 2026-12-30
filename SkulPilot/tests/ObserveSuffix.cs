using System;
using System.IO;
using SkulGym;
using P=SkulGym.AirCourse;
using R=SkulGym.SuffixReview;

internal static partial class AirProbe {
    static readonly P.Flight[] active=new P.Flight[5];
    static int preceding=-2,source=-1;
    static P.Observation before;
    static void Plan(BinaryWriter w,P.Flight f){
        w.Write(f!=null);
        if(f==null)return;
        w.Write(f.time);w.Write(f.support);w.Write(f.first);
        w.Write(f.plan.jump);w.Write(f.plan.dash);w.Write(f.plan.aim.style);
        w.Write(f.plan.aim.x);w.Write(f.score);w.Write(f.landed.x);
        for(int t=0;t<f.time;t++){
            w.Write(f.motion[t]);w.Write(f.px[t]);w.Write(f.py[t]);
        }
    }
    static void ObserveSuffix(Query input,BinaryWriter w,P.Observation q,P.Report free,P.Report protect){
        int t=input.tick;
        bool continued=t==preceding+1;
        Need(t>preceding,"stream order");
        w.Write(input.tracked);w.Write(q.held);w.Write(q.originalX);w.Write(q.goalX);
        w.Write(continued);w.Write(System.Diagnostics.Stopwatch.Frequency);
        w.Write(active.Length);
        for(int m=0;m<active.Length;m++){
            bool on=!continued||active[m]!=null;
            w.Write(m);w.Write(on);
            if(!on)continue;
            var x=R.Select((R.Mode)m,q,before,continued?active[m]:null,
                           source==input.source,free,protect,input.tracked);
            w.Write(x.looked);w.Write(x.protectedSolve);w.Write(x.tookSuffix);
            w.Write(x.proposal);w.Write(x.attempted);w.Write(x.ticks);
            if(x.attempted){
                var v=x.review;var s=v.proposed;
                w.Write((int)v.reasons);w.Write(v.air);w.Write(v.ground);
                w.Write(s==null?-1:s.support);w.Write(s==null?-1:s.first);
                w.Write(s==null?-1:s.time);
                Plan(w,v.eligible);
            }
            Plan(w,x.plan);
            // Never use a pose recorded after a different action by this controller.
            active[m]=x.plan!=null&&x.plan.first==q.incoming?x.plan:null;
        }
        source=input.source;before=q;preceding=t;
    }
}
