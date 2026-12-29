using System;
using System.IO;
using System.Text;
using Tick=System.Diagnostics.Stopwatch;

namespace SkulGym {
    public sealed partial class State {
        internal CharacterRates.Snapshot characterRates;
    }
    // Pure observations. No fallback is recorded as a true rate. A zero
    // time step on an observed channel is distinct from a missing channel.
    internal static class CharacterRates {
        internal struct ClockState {
            internal float elapsed,scale,local;
        }
        internal struct Snapshot {
            internal int mask;
            internal ClockState master,effect,animation,projectile;
            internal long read;
        }
        static BinaryWriter file;
        static long work;
        static int frames;
        static bool Active{get{return file!=null;}}
        internal static void Open(string root){
            if(Active||!ThreatTrace.Active)throw new InvalidOperationException("private clock observation");
            frames=0;work=0;
            file=new BinaryWriter(new FileStream(Path.Combine(root,"actor-steps.bin"),FileMode.CreateNew,FileAccess.Write,FileShare.Read,65536));
            file.Write(Encoding.ASCII.GetBytes("SGTIME01"));file.Write(Tick.Frequency);
        }
        static ClockState Read(Chronometer c,int flag,ref int mask){
            if(c==null)return new ClockState();
            mask|=flag;
            return new ClockState{elapsed=c.deltaTime,scale=c.timeScale,local=c.localTimeScale};
        }
        internal static void Observe(State s,Characters.Character actor){
            if(!Active)return;
            long before=Tick.GetTimestamp();
            var b=new Snapshot();
            var clocks=actor.chronometer;
            if(clocks!=null){
                b.master=Read(clocks.master,1,ref b.mask);
                b.effect=Read(clocks.effect,2,ref b.mask);
                b.animation=Read(clocks.animation,4,ref b.mask);
                b.projectile=Read(clocks.projectile,8,ref b.mask);
            }
            s.actorDt=b.master.elapsed;
            b.read=Tick.GetTimestamp()-before;
            s.characterRates=b;
        }
        static void Write(ClockState c){
            file.Write(c.elapsed);file.Write(c.scale);file.Write(c.local);
        }
        internal static void Emit(State s){
            if(!Active)return;
            long before=Tick.GetTimestamp();var b=s.characterRates;
            if(s.frame!=frames)throw new InvalidOperationException("clock observation order");
            file.Write(s.frame);file.Write(s.room);file.Write(s.unityFrame);file.Write(b.mask);
            file.Write(s.dt);file.Write(s.unityDt);
            Write(b.master);Write(b.effect);Write(b.animation);Write(b.projectile);
            long cost=Tick.GetTimestamp()-before+b.read;
            file.Write(cost);work+=cost;frames++;
        }
        internal static void Close(){
            if(!Active)return;
            file.Write(-1);file.Write(frames);file.Write(work);file.Dispose();file=null;
        }
    }
}
