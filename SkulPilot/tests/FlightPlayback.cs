using System;
using System.IO;
using SkulGym;
using P=SkulGym.AirCourse;
using W=SkulGym.ObservedFlight;

// Same reporter as in the guarded engine build, fed only the current historical observation.
internal static partial class AirProbe {
    static W reader=new W();
    static int last=-2;
    static void MainObservation(Query q,BinaryWriter w){
        var observed=new P.Observation{world=q.now.scene.world,links=q.now.scene.links,body=MotionWorld.From(q.now.pose),
           incoming=q.direction,model=q.now.movement,warnings=q.danger,original=q.target,goal=q.goal,
           held=q.now.pose.held,originalX=q.aim,goalX=q.gx,jump=q.jump,dash=q.dash,known=q.known};
        var x=new W.Boundary{tick=q.tick,room=q.now.scene.room,version=q.now.scene.version,issued=q.direction,
          held=q.now.pose.held,source=q.source,target=q.target,goal=q.goal,actor=0};
        w.Write(System.Diagnostics.Stopwatch.Frequency);
        reader.Measure(w,x,observed,last==q.tick-1,q.tracked);
        last=q.tick;
    }
    static partial void Additional(Query q,BinaryWriter w){MainObservation(q,w);}
}
