using System;
using System.IO;
using System.Text;
using System.Collections.Generic;
using B=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;
using M=SkulGym.ContactPlanner.Move;
using P=SkulGym.ContactPlanner.Plan;
using Clock=System.Diagnostics.Stopwatch;

namespace SkulGym {
    internal sealed partial class ContactPlanner {
        internal ContactRanking.Observed capture;
        internal bool omitPenalty;
        // Isolate the extra search effort. The recorded solve's counters stay unchanged.
        internal ContactRanking.Pass Probe(B body,D d,M candidate,float scale){
            Begin(1024);
            B end;
            bool ok=Fly(body,d,ref candidate,0,scale,out end);
            if(Limited)throw new InvalidDataException("diagnostic limit");
            return new ContactRanking.Pass{ok=ok,work=steps,frame=ok?candidate.frames:0,
                 landing=ok?candidate.arrival:0};
        }
    }

    internal static class ContactRanking {
        internal struct Pass {
            internal bool ok;
            internal int work,frame;
            internal float landing;
        }
        internal sealed class Case {
            internal M move;
            internal B origin;
            internal float rank;
        }
        internal sealed class Observed {
            internal readonly List<Case> pool=new List<Case>();
            internal bool measured,slow,fast;
            internal B pose;
            internal int attempts,limit,spent;
            internal float onward;
            internal void Start(B body,float after){
                attempts++;
                pose=body;onward=after;
                measured=slow=fast=false;limit=spent=0;
                pool.Clear();
            }
            internal void Add(M x,B b,float rank){
                Check(pool.Count<500 && x.valid && !Single.IsNaN(rank) && !Single.IsInfinity(rank),"nominal candidate");
                pool.Add(new Case{move=x,origin=b,rank=rank});
            }
            internal void Receipt(int before,int after,bool lower,bool higher){
                Check(before>220&&after>=0&&after<before&&!measured,"prior budget");
                measured=true;slow=lower;fast=higher;limit=before;spent=before-after;
            }
        }
        internal sealed class Record {
            internal P original,neutral;
            internal int keys,neutralKeys,cost,costOff,index;
            internal bool limited,limitedOff;
            internal Observed history;
            internal List<Row> tested=new List<Row>();
        }
        internal sealed class Row {
            internal int key;
            internal float rank;
            internal M move;
            internal bool reset;
            internal Pass[] left,right;
        }
        static readonly float[] Scales={.965f,1.035f,.98f,1.02f,.94f,1.06f,1f};

        static void Check(bool condition,string message){
            if(!condition)throw new InvalidDataException(message);
        }
        static int Keys(B b,M m,D d){
            if(!m.valid)return -1;
            float dx=m.departure-b.x;
            if(Math.Abs(dx)>Math.Max(.06f,d.walk*.66f)){
                if(b.wall)return -2;
                return dx<0?1:2;
            }
            return ContactPlanner.Keys(b,m,0,d);
        }
        static Pass[] Steps(ContactPlanner helper,B state,D d,M move){
            Pass[] tests=new Pass[Scales.Length];
            for(int k=0;k<tests.Length;k++)tests[k]=helper.Probe(state,d,move,Scales[k]);
            return tests;
        }
        internal static Record Assess(ContactPlanner initial,ContactPlanner replaced,ReplayRoute.Result t,
                       P other,B b,D d){
            var entry=new Record{original=t.actual,neutral=other,cost=initial.steps,costOff=replaced.steps,
                  keys=Keys(b,t.actual.first,d),neutralKeys=Keys(b,other.first,d),
                  limited=initial.Limited,limitedOff=replaced.Limited,history=initial.capture,index=-1};
            var first=t.actual.first;
            if(!first.valid)return entry;
            var stamp=entry.history;
            Check(stamp.pool.Count>0&&stamp.pose.Equals(b),"first edge captured");
            var helper=initial.Fork(true);
            float best=Single.PositiveInfinity;
            foreach(var q in stamp.pool){
                var x=q.move;
                Check(first.edge.Equals(x.edge),"one selected directed edge");
                float rank=x.cost+.32f*Math.Abs(x.arrival-stamp.onward)/Math.Max(.04f,d.walk);
                Check(rank==q.rank,"recorded ranking");
                if(rank<best){best=rank;entry.index=entry.tested.Count;}
                // A: use the original post-selection stress-test pose.
                var probe=b;probe.x=x.departure;
                // B: use the actual nominal sweep pose (approach heading, height and vertical state).
                var result=new Row{rank=rank,key=Keys(b,x,d),move=x,
                  reset=probe.y!=q.origin.y||probe.vy!=q.origin.vy||probe.facing!=q.origin.facing,
                  left=Steps(helper,probe,d,x),right=Steps(helper,q.origin,d,x)};
                var same=result.right[6];
                Check(same.ok&&same.frame==x.frames&&same.landing==x.arrival,"same nominal first contact");
                entry.tested.Add(result);
            }
            Check(entry.index>=0,"winner");
            Row top=entry.tested[entry.index];
            M expected=top.move;
            if(stamp.measured){
                if(!stamp.slow)expected.cost+=21;
                if(!stamp.fast)expected.cost+=21;
                // When the original simulations ran out of budget, success is unknown.
                if(stamp.spent<stamp.limit){
                    Check(top.left[0].ok==stamp.slow&&top.left[1].ok==stamp.fast,"historical perturbations");
                    Check(top.left[0].work+top.left[1].work==stamp.spent,"unmodified charge");
                }
            }
            Check(first.Equals(expected),"exact selected candidate after price");
            return entry;
        }
        static void WriteMove(BinaryWriter w,M m){
            w.Write(m.valid);w.Write(m.edge.source);w.Write(m.edge.target);w.Write(m.edge.op);w.Write(m.edge.index);
            w.Write(m.second);w.Write(m.boost);w.Write(m.delay);w.Write(m.frames);
            w.Write(m.departure);w.Write(m.aim);w.Write(m.arrival);w.Write(m.cost);w.Write(m.lane);
        }
        static void Output(BinaryWriter w,P plan,int key,int steps,bool limit){
            WriteMove(w,plan.first);
            w.Write(plan.complete);w.Write(plan.boundary);w.Write(plan.depth);
            w.Write(plan.cost);w.Write(key);w.Write(steps);w.Write(limit);
        }
        static void Dump(BinaryWriter w,ReplayRoute.Result v){
            var e=v.ranking;
            w.Write(v.index);w.Write(v.tick);w.Write(v.room);w.Write(v.version);
            w.Write(v.start);w.Write(v.goal);w.Write(v.x);w.Write(v.y);w.Write(v.gx);
            Output(w,e.original,e.keys,e.cost,e.limited);
            Output(w,e.neutral,e.neutralKeys,e.costOff,e.limitedOff);
            var trace=e.history;
            w.Write(trace.attempts);w.Write(trace.measured);
            w.Write(trace.limit);w.Write(trace.spent);w.Write(trace.slow);w.Write(trace.fast);
            w.Write(e.index);w.Write(e.tested.Count);
            foreach(var q in e.tested){
                w.Write(q.key);w.Write(q.rank);w.Write(q.reset);
                WriteMove(w,q.move);
                foreach(var group in new[]{q.left,q.right}){
                    foreach(var r in group){
                        w.Write(r.ok);w.Write(r.work);w.Write(r.frame);w.Write(r.landing);
                    }
                }
            }
        }
        public static int Main(string[] args){
            try{
                Check(args.Length==2,"input and output required");
                long t0=Clock.GetTimestamp();
                using(var input=File.OpenRead(args[0]))
                using(var w=new BinaryWriter(new FileStream(args[1],FileMode.CreateNew,FileAccess.Write))){
                    w.Write(Encoding.ASCII.GetBytes("SGRANK01"));
                    w.Write(Scales.Length);
                    foreach(var z in Scales)w.Write(z);
                    if(input.Length==0){
                        w.Write(0);w.Write(0);w.Write(0);
                        Console.WriteLine("ABSENT NO INPUT");
                    }else{
                        ReplayRoute.Receipt records=ReplayRoute.Load(input,2);
                        w.Write(records.rows.Count);w.Write(records.attempts);w.Write(records.skipped);
                        int total=0;
                        foreach(var r in records.rows){Dump(w,r);total+=r.ranking.tested.Count;}
                        Console.WriteLine("VERIFIED "+records.rows.Count+" OPTIONS "+total+" SKIP "+records.skipped);
                    }
                    w.Write(Clock.Frequency);w.Write(Clock.GetTimestamp()-t0);
                }
                return 0;
            }catch(Exception error){Console.Error.WriteLine(error);return 1;}
        }
    }
}
