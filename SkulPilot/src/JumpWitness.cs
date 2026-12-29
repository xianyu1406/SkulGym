using System;
using System.IO;
using System.Text;
using Movement=Characters.Movements.Movement;
using Timer=System.Diagnostics.Stopwatch;

namespace SkulGym {
    public sealed partial class State {
        internal JumpWitness.Sample jumpEvidence;
    }

    // Diagnostic only. The listener never forwards a command to the character.
    // Always sample counts *before* a decision, so later events belong to a
    // later observation even if a callback fires during the current decision.
    internal static class JumpWitness {
        internal const int Read=1,Ground=2,Changed=4,Blocked=8,Bound=16,
                           Ignore=128,AirObserved=256,Valid=512,Restricted=1024;
        internal struct Sample {
            internal int flags,epoch,total,used,buttons,active,groundJumps,airJumps,drops,other,landings,falls;
            internal int kind,proposal,projected,prior;
            internal float impulse,left,right,top;
            internal int surface,features;
            internal long cost;
        }
        static Movement source;
        static BinaryWriter writer;
        static int frames,epoch,ground,air,down,other,land,fall,kind;
        static float impulse;
        static long total;
        internal static bool Active {get{return writer!=null;}}
        internal static void Open(string dir){
            if(Active||!ThreatTrace.Active)throw new InvalidOperationException("isolated observer required");
            frames=epoch=ground=air=down=other=land=fall=0;
            kind=-1;impulse=0;total=0;
            writer=new BinaryWriter(new FileStream(Path.Combine(dir,"jump-events.bin"),FileMode.CreateNew,FileAccess.Write,FileShare.Read,65536));
            writer.Write(Encoding.ASCII.GetBytes("SGJUMP03"));
            writer.Write(Timer.Frequency);
            using(var info=new StreamWriter(new FileStream(Path.Combine(dir,"jump-fields.txt"),FileMode.CreateNew,FileAccess.Write)))
                info.WriteLine("SGJUMP03 unavailable=5,6 support=geometric");
        }
        static void OnJump(Movement.JumpType t,float power){
            kind=(int)t;impulse=power;
            if(t==Movement.JumpType.GroundJump)ground++;
            else if(t==Movement.JumpType.AirJump)air++;
            else if(t==Movement.JumpType.DownJump)down++;
            else other++;
        }
        static void OnLanding(){land++;}
        static void OnFall(){fall++;}
        static void Release(){
            if(!Object.ReferenceEquals(source,null)){
                source.onJump-=OnJump;
                source.onGrounded-=OnLanding;
                source.onFall-=OnFall;
                source=null;
            }
        }
        static void Monitor(Movement m){
            if(Object.ReferenceEquals(m,source))return;
            Release();
            source=m;epoch++;
            source.onJump+=OnJump;
            source.onGrounded+=OnLanding;
            source.onFall+=OnFall;
        }
        static Sample Snapshot(){
            return new Sample{epoch=epoch,total=-1,used=-1,kind=kind,impulse=impulse,
                groundJumps=ground,airJumps=air,drops=down,other=other,landings=land,falls=fall,
                proposal=-1,projected=-1,prior=-1,surface=-2};
        }
        internal static void Observe(State s,Characters.Character p){
            if(!Active)return;
            long start=Timer.GetTimestamp();
            var m=p.movement;
            Monitor(m);
            var v=Snapshot();
            v.used=m.currentAirJumpCount;
            v.flags=Read|(s.grounded?Ground:0)|(s.transformed?Changed:0)|
                (m.blocked!=null&&m.blocked.value?Blocked:0)|(m.binded?Bound:0)|
                // Leave bits 5 and 6 unobserved. Engine platform getters can
                // dereference a retired collider even while grounded. Use only
                // support from the current map's geometry in JointStudy.Final.
                (m.controller.ignorePlatform?Ignore:0)|(s.nativeJump?Restricted:0);
            if(m.airJumpCount!=null){v.flags|=AirObserved;v.total=m.airJumpCount.total;}
            if(s.hasCollider&&!s.blocked&&!s.dialogue&&s.hp>0&&s.sampled==262143)v.flags|=Valid;
            foreach(var act in p.actions){
                if(act==null||act.button!=Characters.Controllers.Button.Jump)continue;
                v.buttons++;
                if(act.isActiveAndEnabled)v.active++;
            }
            v.cost=Timer.GetTimestamp()-start;
            s.jumpEvidence=v;
        }
        internal static bool Propose(State s,int previous,ref int remaining){
            if(!Active)return s.nativeJump&&(previous&16)==0;
            var v=s.jumpEvidence;
            if((v.flags&Read)==0||v.proposal>=0||v.used!=s.airJumpCount||s.transformed)
                throw new InvalidOperationException("unexpected jump observation");
            // A typical non-transformed character may jump without a button
            // registered in its list of active actions. Missing is unknown.
            var signal=v.active>0?JumpAccess.Evidence.Present:JumpAccess.Evidence.Unknown;
            if((v.flags&AirObserved)!=0 && v.total>=0 && v.used>=0)
                remaining=Math.Max(0,v.total-v.used);
            bool choice=JumpAccess.Candidate(signal,s.grounded,remaining,previous);
            v.proposal=choice?1:0;v.projected=remaining;v.prior=previous;
            s.jumpEvidence=v;
            return choice;
        }
        static void Counts(BinaryWriter w,Sample v){
            w.Write(v.epoch);w.Write(v.groundJumps);w.Write(v.airJumps);w.Write(v.drops);w.Write(v.other);
            w.Write(v.landings);w.Write(v.falls);w.Write(v.kind);w.Write(v.impulse);
        }
        internal static void Record(State s,int key){
            if(!Active)return;
            long start=Timer.GetTimestamp();
            if(s.frame!=frames)throw new InvalidOperationException("jump clock");
            var v=s.jumpEvidence;
            if((v.flags&Read)==0)v=Snapshot();
            var w=writer;
            w.Write(s.frame);w.Write(s.room);w.Write(s.unityFrame);w.Write(s.playerId);
            w.Write(s.held);w.Write(key);w.Write(v.flags);w.Write(v.total);w.Write(v.used);
            w.Write(v.buttons);w.Write(v.active);w.Write(v.proposal);w.Write(v.projected);w.Write(v.prior);
            w.Write(v.surface);w.Write(v.features);
            w.Write(v.left);w.Write(v.right);w.Write(v.top);
            Counts(w,v);
            w.Write(v.cost);
            long dt=Timer.GetTimestamp()-start;
            w.Write(dt);total+=v.cost+dt;
            frames++;
        }
        internal static void Close(){
            if(!Active)return;
            Release();
            writer.Write(-1);writer.Write(frames);Counts(writer,Snapshot());
            writer.Write(total);writer.Dispose();writer=null;
        }
    }
}
