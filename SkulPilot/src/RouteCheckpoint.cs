// Ground-planning checkpoints for a private, synchronous shadow comparison.
// This is never a Unity save or a continuation mechanism. No inputs are issued.
using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using Clock=System.Diagnostics.Stopwatch;
using B=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;

namespace SkulGym {
    internal sealed partial class MotionWorld {
        internal void WriteWorld(BinaryWriter w) {
            w.Write(decks.Length);
            foreach(var d in decks){
                w.Write(d.l);w.Write(d.r);w.Write(d.y);
                w.Write(d.thin);w.Write(d.pad);w.Write(d.harm);
            }
            WriteLines(w,walls);WriteLines(w,ceilings);
            w.Write(hazards.Length);
            foreach(float q in hazards)w.Write(q);
        }
        static void WriteLines(BinaryWriter w,Line[] lines) {
            w.Write(lines.Length);
            foreach(var q in lines){w.Write(q.low);w.Write(q.high);w.Write(q.cut);}
        }
    }
    internal sealed partial class HandoffFeedback {
        // Solve never advances a pending physical commitment. Like Fork,
        // copy only observations that have already taken effect.
        internal void WriteApplied(BinaryWriter w) {
            w.Write(Accepted);w.Write(revised.Count);
            foreach(var q in revised){w.Write(q.origin);w.Write(q.claimed);w.Write(q.goal);}
        }
    }
    internal sealed partial class ReachEvidence {
        internal void WriteEvidence(BinaryWriter w) {
            w.Write(height);w.Write(width);w.Write(g);w.Write(jump);
            w.Write(Recorded);w.Write(Current);
            for(int i=0;i<upper.Length;i++){
                w.Write(upper[i]);w.Write(observed[i]);
                for(int j=0;j<sizes[i];j++)w.Write(doubt[i][j]);
            }
        }
    }
    internal sealed partial class ContactPlanner {
        internal static void WriteEdge(BinaryWriter w,Link e) {
            w.Write(e.source);w.Write(e.target);w.Write(e.op);w.Write(e.index);
            w.Write(e.origin);w.Write(e.goal);w.Write(e.price);
        }
        internal void WriteState(BinaryWriter w) {
            scene.WriteWorld(w);
            foreach(var table in graph){
                w.Write(table.Length);
                foreach(var edge in table)WriteEdge(w,edge);
            }
            history.WriteEvidence(w);handoff.WriteApplied(w);
            w.Write(lastFloor);w.Write(priorGoal);w.Write(priorX);
            foreach(bool q in prefix)w.Write(q);
        }
        internal void WriteOutcome(BinaryWriter w,Plan p) {
            var m=p.first;WriteEdge(w,m.edge);
            w.Write(m.second);w.Write(m.boost);w.Write(m.delay);w.Write(m.frames);
            w.Write(m.departure);w.Write(m.aim);w.Write(m.arrival);w.Write(m.cost);
            w.Write(m.lane);w.Write(m.valid);w.Write(p.cost);w.Write(p.depth);
            w.Write(p.complete);w.Write(p.boundary);
            w.Write(steps);w.Write(shots);w.Write(extensions);w.Write(rejected);w.Write(ceilings);
            w.Write(LastSearches);w.Write(LastDenied);w.Write(Excluded);w.Write(Rerouted);
            w.Write(Limited);w.Write(Trained);w.Write(Deferred);w.Write(Upper);
        }
    }
    internal sealed class RouteCheckpoint : IDisposable {
        internal const int MaxRecord=262144, MaxFile=4*1024*1024, MaxRows=256;
        internal const int Synthetic=0, Reconstructed=1, Live=2;
        internal const long Previous=0x323054554F524753L; // SGROUT02
        internal const long Header=0x333054554F524753L; // SGROUT03
        const int TailBytes=32;
        readonly byte[] scratch=new byte[MaxRecord];
        readonly BinaryWriter output,row;
        readonly MemoryStream buffer;
        readonly SHA256 digest;
        int attempted,written,skipped;
        readonly int source;
        bool pending,open,closed;
        long overhead;
        internal RouteCheckpoint(Stream dest,int origin) {
            if(origin<Synthetic||origin>Live||!dest.CanSeek||dest.Position!=0||dest.Length!=0)
                throw new ArgumentException("checkpoint stream");
            source=origin;
            digest=SHA256.Create();
            buffer=new MemoryStream(scratch,0,scratch.Length,true,true);
            row=new BinaryWriter(buffer);
            output=new BinaryWriter(dest);
            output.Write(Header);output.Write(origin);
        }
        internal static void WriteActor(BinaryWriter w,B body,D d,bool extended=true) {
            w.Write(body.x);w.Write(body.y);w.Write(body.vy);w.Write(body.width);w.Write(body.height);
            w.Write(body.facing);w.Write(body.floor);w.Write(body.airLeft);w.Write(body.dashLeft);w.Write(body.dashSide);
            w.Write(body.canDash);w.Write(body.wall);w.Write(body.ceiling);
            w.Write(body.launched);w.Write(body.dropped);w.Write(body.boosted);w.Write(body.ignore);w.Write(body.extraAt);
            w.Write(body.extra==null?-1:body.extra.Length);
            if(body.extra!=null)foreach(float f in body.extra)w.Write(f);
            w.Write(d.walk);w.Write(d.air);w.Write(d.launch);w.Write(d.g);w.Write(d.drop);w.Write(d.reach);
            w.Write(d.duration);w.Write(d.observedDash);w.Write(d.strides);w.Write(d.leaps);
            if(extended){
                w.Write(d.measuredX==null?0:d.measuredX.Length);
                if(d.measuredX!=null){
                    w.Write(d.suspend);
                    foreach(float value in d.measuredX)w.Write(value);
                }
            }else if(d.measuredX!=null)throw new InvalidDataException("v2 cannot contain dash curves");
        }
        internal void Before(int tick,int room,int version,ContactPlanner planner,B body,int goal,float gx,D d) {
            if(closed||pending)throw new InvalidOperationException("unpaired plan");
            long start=Clock.GetTimestamp();
            attempted++;pending=true;
            try{
                if((body.extra!=null&&body.extra.Length>256)||written>=MaxRows||output.BaseStream.Position+TailBytes+36>=MaxFile){skipped++;return;}
                buffer.Position=0;buffer.SetLength(0);
                row.Write(source);row.Write(written);
                row.Write(tick);row.Write(room);row.Write(version);row.Write(goal);row.Write(gx);
                WriteActor(row,body,d);
                try {planner.WriteState(row);}
                catch(NotSupportedException){skipped++;return;}
                // Leave room for all recorded plans and work counters.
                if(buffer.Position>MaxRecord-512){skipped++;return;}
                open=true;
            }finally{overhead+=Clock.GetTimestamp()-start;}
        }
        internal void After(ContactPlanner actual,ContactPlanner.Plan plan,
                            ContactPlanner again,ContactPlanner.Plan check,
                            ContactPlanner off,ContactPlanner.Plan other) {
            if(closed||!pending||attempted<=0||attempted!=written+skipped+(open?1:0))
                throw new InvalidOperationException("unmatched checkpoint");
            pending=false;
            if(!open)return;
            long start=Clock.GetTimestamp();
            actual.WriteOutcome(row,plan);again.WriteOutcome(row,check);off.WriteOutcome(row,other);
            row.Flush();
            int length=checked((int)buffer.Position);
            if(output.BaseStream.Position+length+36+TailBytes>MaxFile)skipped++;
            else {
                var hash=digest.ComputeHash(scratch,0,length);
                output.Write(length);output.Write(scratch,0,length);output.Write(hash);
                written++;
            }
            open=false;
            overhead+=Clock.GetTimestamp()-start;
        }
        public void Dispose(){
            if(closed)return;
            closed=true;
            try{
                if(open||pending||attempted!=written+skipped)throw new InvalidDataException("partial plan");
                output.Write(-1);output.Write(attempted);output.Write(written);output.Write(skipped);
                output.Write(overhead);output.Write(Clock.Frequency);
            }finally{
                try{output.Dispose();}finally{row.Dispose();digest.Dispose();}
            }
        }
    }
}
