// Offline only. All reads are bounded and the solver is called only after
// integrity and numeric checks. Never loads a game, save, model or assembly.
using System;
using System.IO;
using System.Globalization;
using System.Collections.Generic;
using System.Security.Cryptography;
using B=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;
using Link=SkulGym.ContactPlanner.Link;
using Require=SkulGym.ExactRead;

namespace SkulGym {
    internal static class ExactRead {
        internal static int Number(BinaryReader r,int low,int high) {
            int v=r.ReadInt32();if(v<low||v>high)throw new InvalidDataException("integer bounds");
            return v;
        }
        internal static float Finite(BinaryReader r) {
            float v=r.ReadSingle();
            if(float.IsInfinity(v)||float.IsNaN(v))throw new InvalidDataException("nonfinite");
            return v;
        }
        internal static bool Bit(BinaryReader r) {byte b=r.ReadByte();if(b>1)throw new InvalidDataException("flag");return b==1;}
        internal static void Check(bool x,string reason){if(!x)throw new InvalidDataException(reason);}
        internal static void Same(byte[] left,byte[] right,string reason){
            Check(left.Length==right.Length,reason+" length");
            for(int i=0;i<left.Length;i++)if(left[i]!=right[i])
                throw new InvalidDataException(reason+" byte "+i);
        }
    }
    internal sealed partial class MotionWorld {
        static void ReadLines(BinaryReader r,List<float> outList,int axis) {
            int count=Require.Number(r,0,16384);
            for(int i=0;i<count;i++) {
                outList.Add(Require.Finite(r));outList.Add(Require.Finite(r));
                outList.Add(Require.Finite(r));outList.Add(axis);
            }
        }
        internal static MotionWorld ReadWorld(BinaryReader r) {
            var decks=new Deck[Require.Number(r,1,100)];
            for(int i=0;i<decks.Length;i++) {
                float l=Require.Finite(r),right=Require.Finite(r),y=Require.Finite(r);
                Require.Check(l<=right,"deck range");
                decks[i]=new Deck(l,right,y,Require.Bit(r),Require.Bit(r),Require.Bit(r));
            }
            var lines=new List<float>();ReadLines(r,lines,3);ReadLines(r,lines,-1);
            var risks=new float[Require.Number(r,0,65536)];
            Require.Check(risks.Length%4==0,"risks");
            for(int i=0;i<risks.Length;i++)risks[i]=Require.Finite(r);
            return new MotionWorld(decks,lines.ToArray(),risks);
        }
    }
    internal sealed partial class HandoffFeedback {
        internal void ReadApplied(BinaryReader r,int n) {
            Clear();Accepted=Require.Number(r,0,int.MaxValue);
            int count=Require.Number(r,0,16384);
            for(int i=0;i<count;i++){
                var entry=new Promise{origin=Require.Number(r,0,n-1),claimed=Require.Number(r,0,n-1),
                                      goal=Require.Number(r,0,n-1)};
                Require.Check(revised.Add(entry),"repeated feedback");
            }
            Require.Check(Accepted>=revised.Count,"unobserved handoff");
        }
    }
    internal sealed partial class ReachEvidence {
        internal void ReadEvidence(BinaryReader r) {
            height=Require.Finite(r);width=Require.Finite(r);g=Require.Finite(r);jump=Require.Finite(r);
            Recorded=Require.Number(r,0,int.MaxValue);
            Current=Require.Number(r,0,65536);
            int count=0;
            for(int i=0;i<upper.Length;i++){
                upper[i]=Require.Finite(r);observed[i]=Require.Bit(r);
                for(int j=0;j<sizes[i];j++){
                    doubt[i][j]=Require.Bit(r);if(doubt[i][j])count++;
                }
            }
            Require.Check(count==Current&&count<=Recorded,"live reachability state");
        }
    }
    internal sealed partial class ContactPlanner {
        internal static ContactPlanner ReadState(BinaryReader r) {
            var scene=MotionWorld.ReadWorld(r);
            int n=scene.decks.Length;var graph=new Link[n][];
            int left=8192;
            for(int i=0;i<n;i++) {
                int m=Require.Number(r,0,left);left-=m;
                graph[i]=new Link[m];
                for(int j=0;j<m;j++){
                    int a=Require.Number(r,i,i),b=Require.Number(r,0,n-1),
                        op=Require.Number(r,-1,255),index=Require.Number(r,0,65535);
                    float x=Require.Finite(r),gx=Require.Finite(r),price=Require.Finite(r);
                    Require.Check(price>=0,"edge price");
                    graph[i][j]=new Link(a,b,op,x,gx,price,index);
                }
            }
            var p=new ContactPlanner(scene,graph);
            p.history.ReadEvidence(r);
            p.handoff.ReadApplied(r,n);
            p.lastFloor=Require.Number(r,-1,n-1);p.priorGoal=Require.Number(r,-1,n-1);p.priorX=Require.Finite(r);
            for(int j=0;j<n;j++)p.prefix[j]=Require.Bit(r);
            return p;
        }
        internal int Size {get{return graph.Length;}}
    }
    internal sealed class ReplayRoute {
        internal sealed class Result {
            internal int index,tick,room,version,goal,start,marks,filtered;
            internal float gx,x,y;
            internal ContactPlanner.Plan actual,off;
        }
        internal sealed class Receipt {
            internal readonly List<Result> rows=new List<Result>();
            internal int origin,attempts,skipped;
            internal long measurement,frequency;
            internal bool Complete {get{return rows.Count>0&&skipped==0&&attempts==rows.Count;}}
        }
        static B Body(BinaryReader r) {
            var b=new B{x=Require.Finite(r),y=Require.Finite(r),vy=Require.Finite(r),width=Require.Finite(r),height=Require.Finite(r),
                facing=Require.Number(r,-1,1),floor=Require.Number(r,0,99),airLeft=Require.Number(r,0,16),
                dashLeft=Require.Number(r,0,512),dashSide=Require.Number(r,-1,1),canDash=Require.Bit(r),
                wall=Require.Bit(r),ceiling=Require.Bit(r),launched=Require.Bit(r),dropped=Require.Bit(r),boosted=Require.Bit(r),
                ignore=Require.Number(r,-1,99),extraAt=Require.Number(r,0,256)};
            int n=Require.Number(r,-1,256);
            if(n>=0){b.extra=new float[n];for(int j=0;j<n;j++)b.extra[j]=Require.Finite(r);}
            Require.Check(b.width>0&&b.height>0,"body");
            return b;
        }
        static D Dynamics(BinaryReader r,bool extended) {
            var d=new D{walk=Require.Finite(r),air=Require.Finite(r),launch=Require.Finite(r),g=Require.Finite(r),
                drop=Require.Finite(r),reach=Require.Finite(r),duration=Require.Number(r,1,256),
                observedDash=Require.Number(r,0,int.MaxValue),strides=Require.Number(r,0,int.MaxValue),leaps=Require.Number(r,0,int.MaxValue)};
            if(extended){
                int count=Require.Number(r,0,60);
                if(count>0){
                    Require.Check(count==d.duration,"duration");
                    int hold=Require.Number(r,1,count);
                    var points=new float[count];
                    for(int i=0;i<count;i++)points[i]=Require.Finite(r);
                    Require.Check(d.reach==points[count-1],"dash extent");
                    d.Calibrate(points,hold);
                }
            }
            Require.Check(d.walk>0&&d.air>0&&d.g>0&&d.launch>0,"dynamics");
            return d;
        }
        static void Verify(BinaryReader r,ContactPlanner solver,ContactPlanner.Plan plan){
            using(var data=new MemoryStream())using(var w=new BinaryWriter(data)){
                solver.WriteOutcome(w,plan);w.Flush();
                var result=data.ToArray();
                Require.Same(result,r.ReadBytes(result.Length),"reconstructed plan or work counters");
            }
        }
        internal static Result ReadOne(byte[] data,int source,int row,bool extended=true){
            using(var m=new MemoryStream(data,false))using(var r=new BinaryReader(m)){
                Require.Number(r,source,source);Require.Number(r,row,row);
                var t=new Result{index=row,tick=Require.Number(r,0,int.MaxValue),room=Require.Number(r,-1,int.MaxValue),
                    version=Require.Number(r,0,int.MaxValue),goal=Require.Number(r,0,99),gx=Require.Finite(r)};
                int offset=(int)m.Position;
                B b=Body(r);D d=Dynamics(r,extended);
                ContactPlanner p=ContactPlanner.ReadState(r);
                Require.Check(t.goal<p.Size&&b.floor<p.Size&&b.ignore<p.Size,"support range");
                // Confirm byte-for-byte state reconstruction independently of winning
                // a particular comparison. A silent omission can leave the same plan.
                using(var canonical=new MemoryStream())using(var w=new BinaryWriter(canonical)){
                    RouteCheckpoint.WriteActor(w,b,d,extended);p.WriteState(w);w.Flush();
                    byte[] wanted=new byte[(int)m.Position-offset];
                    Buffer.BlockCopy(data,offset,wanted,0,wanted.Length);
                    Require.Same(canonical.ToArray(),wanted,"round-trip inputs");
                }
                t.start=b.floor;t.x=b.x;t.y=b.y;t.marks=p.handoff.Changes;
                ContactPlanner same=p.Fork(true),off=p.Fork(false);
                t.actual=p.Solve(b,t.goal,t.gx,d);t.filtered=p.Rerouted;
                var duplicate=same.Solve(b,t.goal,t.gx,d);
                t.off=off.Solve(b,t.goal,t.gx,d);
                Verify(r,p,t.actual);Verify(r,same,duplicate);Verify(r,off,t.off);
                Require.Check(t.actual.Equals(duplicate),"duplicate controller disagreement");
                Require.Check(m.Position==m.Length,"trailing row data");
                return t;
            }
        }
        internal static Receipt Load(Stream stream,int source){
            Require.Check(source>=0&&source<=2&&stream.CanSeek&&stream.Position==0&&
                stream.Length>=44&&stream.Length<=RouteCheckpoint.MaxFile,"bounded file");
            using(var r=new BinaryReader(stream))using(var sha=SHA256.Create()) {
                long header=r.ReadInt64();
                Require.Check(header==RouteCheckpoint.Header||header==RouteCheckpoint.Previous,"header");
                var doc=new Receipt{origin=Require.Number(r,source,source)};
                int length;
                while((length=r.ReadInt32())!=-1){
                    Require.Check(length>=1&&length<=RouteCheckpoint.MaxRecord&&doc.rows.Count<RouteCheckpoint.MaxRows&&
                            stream.Length-stream.Position>=length+32+32,"record limit or incomplete footer");
                    var payload=r.ReadBytes(length);var expected=r.ReadBytes(32);
                    Require.Same(sha.ComputeHash(payload),expected,"record integrity");
                    doc.rows.Add(ReadOne(payload,source,doc.rows.Count,header==RouteCheckpoint.Header));
                }
                doc.attempts=Require.Number(r,0,int.MaxValue);int count=Require.Number(r,0,RouteCheckpoint.MaxRows);
                doc.skipped=Require.Number(r,0,int.MaxValue);
                doc.measurement=r.ReadInt64();doc.frequency=r.ReadInt64();
                Require.Check(doc.frequency>0&&doc.measurement>=0&&count==doc.rows.Count&&
                    doc.attempts==(long)doc.skipped+count&&stream.Position==stream.Length,"closure");
                return doc;
            }
        }
        static string Code(ContactPlanner.Plan p) {
            var a=p.first;
            return String.Join("\t",a.valid?a.edge.target:-1,a.valid?a.edge.op:-1,p.depth,
                       a.departure.ToString("R"),a.aim.ToString("R"),a.delay,a.second,a.boost);
        }
        public static int Main(string[] args) {
            try { return Execute(args); }
            catch(Exception error) {
                Console.Error.WriteLine("Checkpoint verification failed. "+error.Message);
                return 1;
            }
        }
        static int Execute(string[] args) {
            CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
            if(args.Length!=2)throw new ArgumentException("file and origin 0=synthetic 1=reconstructed 2=live");
            Receipt q;
            using(var file=File.OpenRead(args[0]))q=Load(file,int.Parse(args[1]));
            Console.WriteLine("index\ttick\troom\tversion\tfrom\tgoal\tgoalX\tx\ty\tmarks\tfiltered\tto\top\tdepth\tlaunch\taim\tdelay\tjump\tdash\taltTo\taltOp\taltDepth\taltLaunch\taltAim\taltDelay\taltJump\taltDash");
            foreach(var x in q.rows)Console.WriteLine(String.Join("\t",x.index,x.tick,x.room,x.version,x.start,x.goal,
                x.gx.ToString("R"),x.x.ToString("R"),x.y.ToString("R"),x.marks,x.filtered,Code(x.actual),Code(x.off)));
            Console.Error.WriteLine("origin "+q.origin+" plans "+q.rows.Count+" skipped "+q.skipped+
                                    " measurement_ms "+(1000.0*q.measurement/q.frequency).ToString("F4"));
            return q.Complete?0:2;
        }
    }
}
