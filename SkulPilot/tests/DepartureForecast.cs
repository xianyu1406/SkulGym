using System;
using System.IO;
using System.Text;
using B=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;
using M=SkulGym.ContactPlanner.Move;

namespace SkulGym {
    internal sealed partial class ContactPlanner {
        internal MotionWorld Map {get{return scene;}}
    }

    // Positions and later controller buttons are NEVER consulted in SimulatePlan.
    internal static class DepartureForecast {
        const int Span=120;
        internal struct Step {
            internal B body;
            internal int action;
        }
        static void Test(bool ok,string why){
            if(!ok)throw new InvalidDataException(why);
        }
        static Step[] SimulatePlan(MotionWorld map,D d,M candidate,B start){
            var steps=new Step[Span];
            B pose=start;
            for(int age=0;age<Span;age++){
                int key=ContactPlanner.Keys(pose,candidate,age,d);
                map.Step(ref pose,d,key);
                steps[age]=new Step{body=pose,action=key};
                if(pose.floor>=0){
                    Array.Resize(ref steps,age+1);
                    break;
                }
            }
            return steps;
        }
        static B Nominal(ReplayRoute.Result q){
            M m=q.actual.first;B b=q.startPose;
            Test(m.valid&&m.edge.op==1&&m.edge.source==q.start&&b.floor==q.start,"guided jump");
            float stride=Math.Max(.04f,q.values.walk);
            bool walk=Math.Abs(m.departure-b.x)/stride>1;
            if(walk)b.facing=m.departure>b.x?1:-1;
            b.x=m.departure;b.y=q.scene.decks[q.start].y;b.vy=0;
            return b;
        }
        static B Read(BinaryReader r,int source){
            var m=new MotorFrame{x=r.ReadSingle(),y=r.ReadSingle(),vy=r.ReadSingle()/60f,width=r.ReadSingle(),height=r.ReadSingle(),
                  heading=r.ReadInt32(),air=r.ReadInt32(),ground=r.ReadBoolean(),ready=r.ReadBoolean(),surface=source};
            Test(m.width>.04f&&m.height>.2f&&m.air>=0,"measured body");
            return MotionWorld.From(m);
        }
        static void Write(BinaryWriter dst,Step[] steps){
            dst.Write(steps.Length);
            foreach(var q in steps){
                dst.Write(q.action);dst.Write(q.body.floor);dst.Write(q.body.x);dst.Write(q.body.y);
                dst.Write(q.body.vy);dst.Write(q.body.ceiling);dst.Write(q.body.wall);
            }
        }
        static void ReadOne(BinaryReader r,BinaryWriter dst,ReplayRoute.Receipt batch){
            int index=r.ReadInt32();int source=r.ReadInt32(),t=r.ReadInt32();
            Test(index>=0&&index<batch.rows.Count,"source record");
            var q=batch.rows[index];M m=q.actual.first;
            Test(q.index==index&&q.tick==source&&t>=source&&t<source+36,"binding");
            int length=r.ReadInt32();
            Test(length>=1&&length<=Span,"trajectory length");
            var observed=Read(r,q.start);
            Test(observed.floor==q.start,"confirmed origin");
            var simulated=SimulatePlan(q.scene,q.values,m,Nominal(q));
            var final=simulated[simulated.Length-1].body;
            Test(simulated.Length==m.frames&&final.floor==m.edge.target&&final.x==m.arrival,
                 "previous plan and first contact");
            // This branch only knows the pre-action pose and the queued plan.
            var started=SimulatePlan(q.scene,q.values,m,observed);
            // Later measurements are read solely for post-hoc diagnosis below.
            B body=observed;
            var actual=new Step[length];var predicted=new int[length];int at=0;bool landed=false;
            for(int age=0;age<length;age++){
                B current=age==0?observed:Read(r,q.start);
                int applied=r.ReadInt32();
                Test((applied&~59)==0&&(applied&3)!=3,"movement command");
                predicted[age]=ContactPlanner.Keys(current,m,age,q.values);
                if(!landed){
                    q.scene.Step(ref body,q.values,applied);
                    actual[age]=new Step{body=body,action=applied};
                    at++;
                    landed=body.floor>=0;
                }
            }
            Array.Resize(ref actual,at);
            dst.Write(index);dst.Write(t);dst.Write(length);
            Write(dst,simulated);Write(dst,started);Write(dst,actual);
            foreach(int v in predicted)dst.Write(v);
        }

        public static int Main(string[] args){
            try{
                Test(args.Length==2,"files");
                using(var input=File.OpenRead(args[0]))using(var r=new BinaryReader(input))
                using(var dst=new BinaryWriter(new FileStream(args[1],FileMode.CreateNew,FileAccess.Write))){
                    Test(Encoding.ASCII.GetString(r.ReadBytes(8))=="SGTAKE01","format");
                    int size=r.ReadInt32();Test(size>=44&&size<=4194304,"route bytes");
                    var packet=r.ReadBytes(size);Test(packet.Length==size,"short input");
                    ReplayRoute.Receipt batch;
                    using(var src=new MemoryStream(packet,false))batch=ReplayRoute.Load(src,2);
                    Test(batch.skipped==0&&batch.rows.Count==batch.attempts,"all ground observations");
                    int count=r.ReadInt32();Test(count>=0&&count<=batch.rows.Count,"trial count");
                    dst.Write(Encoding.ASCII.GetBytes("SGAIR001"));dst.Write(count);
                    for(int j=0;j<count;j++)ReadOne(r,dst,batch);
                    Test(input.Position==input.Length,"trailing data");
                    Console.WriteLine("PASS records "+count+" solves "+batch.rows.Count);
                }
                return 0;
            }catch(Exception e){Console.Error.WriteLine(e);return 1;}
        }
    }
}
