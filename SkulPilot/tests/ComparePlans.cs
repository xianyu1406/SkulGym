using System;
using System.IO;
using System.Text;
using System.Globalization;
using SkulGym;
using H=SkulGym.JointHorizon;
using B=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;
using Plan=SkulGym.ContactPlanner.Plan;

namespace SkulGym {
    internal sealed partial class MotionWorld {
        // Geometry is read-only during both solves.
        MotionWorld(MotionWorld source,Descent rule){
            decks=source.decks;walls=source.walls;ceilings=source.ceilings;
            hazards=source.hazards;descent=rule;
        }
        internal MotionWorld CarriedOffset(){
            return new MotionWorld(this,Descent.OffsetWithCarry);
        }
    }
    internal sealed partial class ContactPlanner {
        internal ContactPlanner ChangeDescent(){
            var other=new ContactPlanner(scene.CarriedOffset(),graph);
            history.CopyInto(other.history);handoff.CopyAppliedInto(other.handoff);
            other.lastFloor=lastFloor;other.priorGoal=priorGoal;other.priorX=priorX;
            Array.Copy(prefix,other.prefix,prefix.Length);
            return other;
        }
    }
    internal static class ComparePlans {
        internal static int Key(Plan plan,B b,D d){
            if(!plan.first.valid)return -1;
            var m=plan.first;
            float dx=m.departure-b.x;
            if(Math.Abs(dx)>Math.Max(.06f,d.walk*.66f)){
                // The recorded body only has a combined wall flag.
                if(b.wall)return -2;
                return dx<0?1:2;
            }
            return ContactPlanner.Keys(b,m,0,d);
        }
        static void Need(bool x,string name){
            if(!x)throw new InvalidDataException(name);
        }
        static void Write(BinaryWriter dst,Plan p,int key,int work,bool hit){
            dst.Write(p.first.valid);dst.Write(p.complete);dst.Write(p.boundary);
            dst.Write(p.depth);dst.Write(p.cost);dst.Write(key);dst.Write(work);dst.Write(hit);
            var x=p.first;
            dst.Write(x.edge.source);dst.Write(x.edge.target);dst.Write(x.edge.op);dst.Write(x.edge.index);
            dst.Write(x.second);dst.Write(x.boost);dst.Write(x.delay);dst.Write(x.frames);
            dst.Write(x.departure);dst.Write(x.aim);dst.Write(x.arrival);dst.Write(x.cost);dst.Write(x.lane);
        }
        static void Ground(BinaryWriter dst,byte[] input){
            dst.Write(input.Length>0);
            if(input.Length==0)return;
            using(var mem=new MemoryStream(input,false)){
                var result=ReplayRoute.Load(mem,2);
                dst.Write(result.rows.Count);dst.Write(result.attempts);dst.Write(result.skipped);
                foreach(var r in result.rows){
                    dst.Write(r.tick);dst.Write(r.room);dst.Write(r.version);dst.Write(r.start);dst.Write(r.goal);
                    dst.Write(r.x);dst.Write(r.y);dst.Write(r.gx);
                    Write(dst,r.actual,r.oldAction,r.oldSteps,r.declineOld);
                    Write(dst,r.proposal,r.newAction,r.newSteps,r.declineNew);
                }
            }
        }
        static H.Outcome Final(H.Result r){return r.selected==r.baseIndex?r.stay:r.best;}
        static void Details(BinaryWriter w,H h,H.Result r){
            Need(r.valid,"valid actor");
            w.Write(h.targets[r.selected].id);w.Write(h.targets[r.nominal].id);w.Write(r.unanimous);
            foreach(var p in new[]{Final(r),r.stay,r.best,r.attack,r.defense}){
                w.Write(h.targets[p.actor].id);w.Write(p.path);w.Write(h.choices[p.path].Keys(0));
                w.Write(p.first);w.Write(p.window);w.Write(p.floor);w.Write(p.clipped);
                w.Write(p.score);w.Write(p.finishX);w.Write(p.finishY);w.Write(p.risk);w.Write(p.loss);
            }
        }
        static int Joint(BinaryWriter dst,byte[] input){
            var h=new H();MotionWorld original=null,offset=null;
            int room=0,version=0,scenes=0,n=0,last=-1;
            using(var body=new MemoryStream(input,false))using(var reader=new BinaryReader(body)){
                Need(Encoding.ASCII.GetString(reader.ReadBytes(8))=="SGJOIN01"&&reader.ReadInt32()==H.Horizon&&reader.ReadInt64()>0,"joint magic");
                for(;;){
                    int x=reader.ReadByte();
                    if(x==0){
                        Need(reader.ReadInt32()==scenes&&reader.ReadInt32()==n&&reader.ReadInt32()==last&&body.Position==body.Length,"closure");
                        dst.Write(-1);dst.Write(n);return n;
                    }
                    if(x==1){
                        room=reader.ReadInt32();version=reader.ReadInt32();
                        original=CheckJointTape.ReadWorld(reader);offset=original.CarriedOffset();scenes++;
                        continue;
                    }
                    Need(x==2&&original!=null,"ordered input");
                    int t=reader.ReadInt32();Need(t>last&&reader.ReadInt32()==room&&reader.ReadInt32()==version,"scene");
                    n++;last=t;
                    string name=reader.ReadString();
                    int held=reader.ReadInt32(),winner=reader.ReadInt32();
                    var state=CheckJointTape.Context(reader,h);
                    Need(reader.ReadInt64()>=0&&winner>=0&&winner<h.targetCount,"target choice");
                    var left=h.Propose(state,original,winner);CheckJointTape.Verify(reader,left);
                    var right=h.Propose(state,offset,winner);
                    Need(left.valid&&right.valid&&left.calls==right.calls,"same opportunity count");
                    bool down=state.canJump&&state.body.floor>=0&&original.decks[state.body.floor].thin;
                    if(!down)Need(left.Equals(right),"ineligible change");
                    dst.Write(t);dst.Write(room);dst.Write(version);dst.Write(held);dst.Write(h.targets[winner].id);dst.Write(down);
                    Details(dst,h,left);Details(dst,h,right);
                }
            }
        }
        static byte[] Packet(BinaryReader r){
            int size=r.ReadInt32();Need(size>=0&&size<=256*1024*1024,"packet size");
            byte[] data=r.ReadBytes(size);Need(data.Length==size,"truncated packet");return data;
        }
        public static int Main(string[] args){
            try{
                using(var f=File.OpenRead(args[0]))using(var r=new BinaryReader(f))
                using(var dst=new BinaryWriter(new FileStream(args[1],FileMode.CreateNew,FileAccess.Write))){
                    Need(Encoding.ASCII.GetString(r.ReadBytes(8))=="SGREACH1","comparator");
                    dst.Write(Encoding.ASCII.GetBytes("SGCHOOS1"));
                    Ground(dst,Packet(r));int n=Joint(dst,Packet(r));
                    Need(f.Position==f.Length,"excess data");
                    Console.WriteLine("PASS original decisions "+n);
                }
                return 0;
            }catch(Exception ex){Console.Error.WriteLine(ex.Message);return 1;}
        }
    }
}
