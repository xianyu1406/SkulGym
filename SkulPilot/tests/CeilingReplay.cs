using System;
using System.Text;
using System.IO;
using SkulGym;
using Body=SkulGym.MotionWorld.Body;
using Dynamics=SkulGym.MotionFeedback.Dynamics;
using Plan=SkulGym.ContactPlanner.Plan;
using H=SkulGym.JointHorizon;
using Watch=System.Diagnostics.Stopwatch;

namespace SkulGym {
    // An offline overlay. All measured surfaces and contact histories stay frozen.
    internal sealed partial class MotionWorld {
        readonly int roofArm;
        readonly float learnedClearance;
        internal int newSignals, shortened;
        internal MotionWorld(MotionWorld source,int arm,float clearance){
            if(arm<0 || arm>3 || Single.IsNaN(clearance) || clearance<.017f || clearance>=1)
                throw new InvalidDataException("clearance condition");
            roofArm=arm;learnedClearance=clearance;
            decks=source.decks;walls=source.walls;ceilings=source.ceilings;
            hazards=source.hazards;descent=source.descent;
        }
        // Only called for an ascending step which the original model did not clip.
        internal void Supplement(ref Body b,float endX,ref float endY){
            float left=Math.Min(b.x,endX)-b.width;
            float right=Math.Max(b.x,endX)+b.width;
            float lowest=float.PositiveInfinity;
            foreach(var cap in ceilings){
                if(right<=cap.low+.012f||left>=cap.high-.012f)continue;
                if(b.y+b.height<=cap.cut+.022f && endY+b.height>=cap.cut-learnedClearance)
                    lowest=Math.Min(lowest,cap.cut);
            }
            if(float.IsPositiveInfinity(lowest))return;
            newSignals++;
            if((roofArm&1)!=0)b.ceiling=true;
            if((roofArm&2)!=0){
                // Never push the simulated body higher than the original motion.
                float next=Math.Min(endY,Math.Max(b.y,lowest-b.height-learnedClearance));
                if(next<endY)shortened++;
                endY=next;b.vy=0;
            }
        }
    }

    internal sealed partial class ContactPlanner {
        internal MotionWorld Space {get{return scene;}}
        internal ContactPlanner WithClearance(int mode,float gap){
            var other=new ContactPlanner(new MotionWorld(scene,mode,gap),graph);
            history.CopyInto(other.history);handoff.CopyAppliedInto(other.handoff);
            other.lastFloor=lastFloor;other.priorGoal=priorGoal;other.priorX=priorX;
            Array.Copy(prefix,other.prefix,prefix.Length);
            return other;
        }
    }

    internal static class CeilingReplay {
        static float gap;
        const int Arms=4;
        static void Check(bool v,string s){if(!v)throw new InvalidDataException(s);}

        internal struct GroundValue {
            internal Plan result;
            internal int keys,steps,additional,shorter;
            internal bool limited;
            internal long elapsed;
        }
        internal static int Keys(Plan p,Body b,Dynamics d){
            if(!p.first.valid)return -1;
            var m=p.first;
            float dx=m.departure-b.x;
            if(Math.Abs(dx)>Math.Max(.06f,d.walk*.66f)){
                if(b.wall)return -2;
                return dx<0?1:2;
            }
            return ContactPlanner.Keys(b,m,0,d);
        }
        internal static ContactPlanner[] Copies(ContactPlanner p){
            var forks=new ContactPlanner[Arms];
            for(int mode=0;mode<Arms;mode++)forks[mode]=p.WithClearance(mode,gap);
            return forks;
        }
        internal static GroundValue[] CompareGround(ContactPlanner original,ContactPlanner[] copies,
                           ReplayRoute.Result row,Body body,Dynamics d,long referenceTicks){
            var result=new GroundValue[Arms];
            for(int j=0;j<Arms;j++){
                int mode=(row.index+j)%Arms;
                var p=copies[mode];
                long t=Watch.GetTimestamp();
                Plan v=p.Solve(body,row.goal,row.gx,d);
                long duration=Watch.GetTimestamp()-t;
                int count=p.Space.newSignals;
                if(mode==0||count==0){
                    Check(v.Equals(row.actual)&&original.steps==p.steps&&original.Limited==p.Limited,
                          "unchanged ground query");
                }
                Check(mode!=0||count==0,"control exposure");
                result[mode]=new GroundValue{result=v,keys=Keys(v,body,d),steps=p.steps,limited=p.Limited,
                    additional=count,shorter=p.Space.shortened,elapsed=duration};
            }
            Check(referenceTicks>=0,"time");
            return result;
        }
        static void Ground(BinaryWriter w,byte[] bytes){
            w.Write(bytes.Length>0);
            if(bytes.Length==0)return;
            using(var m=new MemoryStream(bytes,false)){
                var result=ReplayRoute.Load(m,2);
                w.Write(result.rows.Count);w.Write(result.attempts);w.Write(result.skipped);
                foreach(var r in result.rows){
                    w.Write(r.tick);w.Write(r.room);w.Write(r.version);w.Write(r.start);w.Write(r.goal);
                    w.Write(r.x);w.Write(r.y);w.Write(r.gx);
                    foreach(var arm in r.values){
                        var p=arm.result;
                        w.Write(p.first.valid);w.Write(p.complete);w.Write(p.boundary);
                        w.Write(p.depth);w.Write(p.cost);w.Write(arm.keys);w.Write(arm.steps);w.Write(arm.limited);
                        var x=p.first;
                        w.Write(x.edge.source);w.Write(x.edge.target);w.Write(x.edge.op);w.Write(x.edge.index);
                        w.Write(x.second);w.Write(x.boost);w.Write(x.delay);w.Write(x.frames);
                        w.Write(x.departure);w.Write(x.aim);w.Write(x.arrival);w.Write(x.cost);w.Write(x.lane);
                        w.Write(arm.additional);w.Write(arm.shorter);w.Write(arm.elapsed);
                    }
                }
            }
        }
        struct Combat {
            internal H.Result result;
            internal int additional,shorter;
            internal long elapsed;
        }
        static H.Outcome Final(H.Result r){return r.selected==r.baseIndex?r.stay:r.best;}
        static void Details(BinaryWriter w,H h,Combat arm){
            var r=arm.result;
            Check(r.valid,"valid decision");
            w.Write(h.targets[r.selected].id);w.Write(h.targets[r.nominal].id);w.Write(r.unanimous);
            foreach(var p in new[]{Final(r),r.stay,r.best,r.attack,r.defense}){
                w.Write(h.targets[p.actor].id);w.Write(p.path);w.Write(h.choices[p.path].Keys(0));
                w.Write(p.first);w.Write(p.window);w.Write(p.floor);w.Write(p.clipped);
                w.Write(p.score);w.Write(p.finishX);w.Write(p.finishY);w.Write(p.risk);w.Write(p.loss);
            }
            w.Write(arm.additional);w.Write(arm.shorter);w.Write(arm.elapsed);
        }
        static int Joint(BinaryWriter w,byte[] bytes){
            var h=new H();
            MotionWorld original=null;
            var worlds=new MotionWorld[Arms];
            int room=0,version=0,scenes=0,n=0,last=-1;
            var results=new Combat[Arms];
            using(var body=new MemoryStream(bytes,false))using(var reader=new BinaryReader(body)){
                Check(Encoding.ASCII.GetString(reader.ReadBytes(8))=="SGJOIN01"&&
                    reader.ReadInt32()==H.Horizon&&reader.ReadInt64()>0,"joint header");
                for(;;){
                    int x=reader.ReadByte();
                    if(x==0){
                        Check(reader.ReadInt32()==scenes&&reader.ReadInt32()==n&&reader.ReadInt32()==last
                            &&body.Position==body.Length,"complete tape");
                        w.Write(-1);w.Write(n);return n;
                    }
                    if(x==1){
                        room=reader.ReadInt32();version=reader.ReadInt32();
                        original=CheckJointTape.ReadWorld(reader);scenes++;
                        for(int j=0;j<Arms;j++)worlds[j]=new MotionWorld(original,j,gap);
                        continue;
                    }
                    Check(x==2&&original!=null,"ordered input");
                    int t=reader.ReadInt32();
                    Check(t>last&&reader.ReadInt32()==room&&reader.ReadInt32()==version,"scene");
                    n++;last=t;
                    reader.ReadString();
                    int held=reader.ReadInt32(),winner=reader.ReadInt32();
                    var state=CheckJointTape.Context(reader,h);
                    Check(reader.ReadInt64()>=0&&winner>=0&&winner<h.targetCount,"target choice");
                    var known=h.Propose(state,original,winner);
                    CheckJointTape.Verify(reader,known);
                    for(int j=0;j<Arms;j++){
                        int a=(j+n)%Arms;
                        MotionWorld world=worlds[a];
                        world.newSignals=world.shortened=0;
                        long start=Watch.GetTimestamp();
                        var option=h.Propose(state,world,winner);
                        long duration=Watch.GetTimestamp()-start;
                        Check(known.valid&&option.valid&&known.calls==option.calls,"same proposals");
                        if(a==0||world.newSignals==0)Check(known.Equals(option),"unchanged decision");
                        Check(a!=0||world.newSignals==0,"baseline");
                        results[a]=new Combat{result=option,additional=world.newSignals,
                                  shorter=world.shortened,elapsed=duration};
                    }
                    w.Write(t);w.Write(room);w.Write(version);w.Write(held);w.Write(h.targets[winner].id);
                    foreach(var arm in results)Details(w,h,arm);
                }
            }
        }
        static byte[] Packet(BinaryReader r){
            int size=r.ReadInt32();Check(size>=0&&size<=256*1024*1024,"packet size");
            byte[] data=r.ReadBytes(size);Check(data.Length==size,"packet truncated");return data;
        }
        static void Fixture(){
            // A strictly ascending pass under an edge. The endpoint is outside the cap.
            var deck=new MotionWorld.Deck[0];
            var world=new MotionWorld(deck,new float[]{-1f,1f,1.1f,-1},null);
            for(int i=0;i<4;i++){
                var c=new MotionWorld(world,i,.03f);
                Body b=new Body{x=1f,y=0f,vy=.2f,width=.15f,height=1f};
                float end=.2f;
                if(i!=0)c.Supplement(ref b,1.55f,ref end);
                Check(b.ceiling==((i&1)!=0),"signal");
                Check(((i&2)!=0)==(b.vy==0f),"vertical response");
                Check(end>=b.y&&end<=.2f&&((i&2)!=0||end==.2f),"bounded motion");
                Check(c.newSignals==(i==0?0:1),"one event");
            }
            var root=new Random(7730);
            for(int n=0;n<10000;n++){
                float start=(float)root.NextDouble()*5f-2.5f;
                var b=new Body{x=start,y=(float)root.NextDouble()*.14f,vy=.13f,width=.31f,height=1f};
                float end=b.y+(float)root.NextDouble()*.3f;float unconstrained=end;
                var c=new MotionWorld(world,3,.03f);
                c.Supplement(ref b,start+.08f,ref end);
                Check(end>=b.y&&end<=unconstrained,"vertical bounds");
            }
            Console.WriteLine("PASS 10016");
        }
        public static int Main(string[] args){
            try{
                if(args.Length==0){Fixture();return 0;}
                Check(args.Length==2,"arguments");
                using(var f=File.OpenRead(args[0]))using(var r=new BinaryReader(f))
                using(var dst=new BinaryWriter(new FileStream(args[1],FileMode.CreateNew,FileAccess.Write))){
                    Check(Encoding.ASCII.GetString(r.ReadBytes(8))=="SGROOF01","header");
                    gap=r.ReadSingle();
                    Check(gap>=.017f&&gap<1f,"learned gap");
                    dst.Write(Encoding.ASCII.GetBytes("SGCAPS01"));
                    dst.Write(gap);dst.Write(Watch.Frequency);
                    Ground(dst,Packet(r));int n=Joint(dst,Packet(r));
                    Check(f.Position==f.Length,"trailing data");
                    Console.WriteLine("PASS original joint "+n+" arms "+Arms);
                }
                return 0;
            }catch(Exception ex){Console.Error.WriteLine(ex.Message);return 1;}
        }
    }
}
