using System;
using System.IO;
using SkulGym;
using P=SkulGym.AirCourse;
using Roll=SkulGym.PlanRetention;

internal static partial class AirProbe {
    static void Report(BinaryWriter w,Roll.Run r){
        w.Write((int)r.scheme);w.Write((int)r.stop);
        w.Write(r.firstArrival);w.Write(r.firstSupport);w.Write(r.firstKey);
        w.Write(r.firstJump);w.Write(r.firstDash);w.Write(r.initial);
        w.Write(r.finalSupport);w.Write(r.steps);w.Write(r.updates);
        w.Write(r.work);w.Write(r.spent);w.Write(r.rows.Count);
        foreach(var row in r.rows){
            w.Write(row.index);w.Write(row.held);w.Write(row.priorDeck);
            w.Write(row.arrival);w.Write(row.prospect);w.Write(row.origin);w.Write(row.plannedLanding);
            w.Write(row.plannedLeap);w.Write(row.plannedDash);w.Write(row.key);w.Write(row.landed);
            w.Write(row.consumed);w.Write(row.work);
            w.Write(row.solved);w.Write(row.used);w.Write(row.free);w.Write(row.carried);
            w.Write(row.before);w.Write(row.quote);w.Write(row.remaining);w.Write(row.after);
            w.Write(row.x);w.Write(row.y);w.Write(row.vy);w.Write(row.elapsed);
        }
    }
    static partial void Additional(Query q,BinaryWriter w){
        var observed=new P.Observation{world=q.now.scene.world,links=q.now.scene.links,body=MotionWorld.From(q.now.pose),
           model=q.now.movement,warnings=q.danger,original=q.target,goal=q.goal,held=q.now.pose.held,
           originalX=q.aim,goalX=q.gx,jump=q.jump,dash=q.dash,known=q.known,elapsed=0};
        Need(q.now.pose.held>=0&&q.now.sent<=2,"known request");
        w.Write(System.Diagnostics.Stopwatch.Frequency);
        w.Write(5);
        for(int j=0;j<5;j++){
            var score=Roll.Simulate(observed,(Roll.Mode)((q.tick+j)%5));
            Report(w,score);
        }
    }
}
