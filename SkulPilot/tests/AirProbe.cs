using System;
using System.IO;
using System.Text;
using System.Collections.Generic;
using SkulGym;
using D=SkulGym.MotionFeedback.Dynamics;
using B=SkulGym.MotionWorld.Body;
using H=SkulGym.JointHorizon;

// Streaming single-session diagnostic. None of these types can send a control.
internal static partial class AirProbe {
    sealed class Query {
        internal State now;
        internal int tick,source,target,goal,direction;
        internal bool jump,dash,known,tracked;
        internal float aim,gx;
        internal H danger;
    }
    struct Forecast {
        internal int age,mask,hits;
        internal B pose;
    }
    static Query Input(BinaryReader data,State state,int tick){
        var q=new Query{now=state,tick=tick};
        var s=state.scene;
        Need(s!=null && state.pose.valid && !state.pose.ground && !state.pose.dashing && s.tick<=tick,"current airborne pose");
        int max=s.world.decks.Length-1;
        q.source=Count(data,max);q.target=Count(data,max);q.goal=Count(data,max);
        q.aim=F(data);q.gx=F(data);
        Need(s.version==data.ReadInt32(),"visible geometry");
        q.direction=Count(data,2);
        q.jump=data.ReadBoolean();q.dash=data.ReadBoolean();q.known=data.ReadBoolean();
        Need(!q.jump || state.remaining>0&&!state.pose.ceiling&&(state.pose.held&16)==0,"jump authority");
        Need(!q.dash || state.pose.ready&&(state.pose.held&32)==0,"dash authority");
        Need(state.sent==q.direction,"eligible original control");
        q.danger=new H();
        int n=Count(data,H.MaxDanger);
        Need(q.known||n==0,"absent danger channel");
        for(int k=0;k<n;k++){
            var v=new H.Exposure{x=F(data),y=F(data),vx=F(data),vy=F(data),w=F(data),h=F(data),
                amount=F(data),ux=F(data),uy=F(data),rx=F(data),ry=F(data),
                start=data.ReadInt32(),end=data.ReadInt32()};
            q.danger.Add(v);
        }
        Need(q.danger.hazardCount==n,"hazards");
        q.tracked=data.ReadBoolean();
        return q;
    }
    static int Contact(Query q,B b,int age){
        int flags=(b.ceiling?1:0)|(b.wall?2:0);
        var world=q.now.scene.world;
        if(world.Exposed(b)||b.floor>=0&&world.decks[b.floor].harm)flags|=4;
        if(q.known&&age<=H.Horizon){
            flags|=8;
            for(int k=0;k<q.danger.hazardCount;k++)
                if(q.danger.hazards[k].Contains(b,age)){flags|=16;break;}
        }
        return flags;
    }
    static int Aim(float x,float goal,float band){
        return goal-x>band?2:goal-x< -band?1:0;
    }
    static void Write(BinaryWriter w,Forecast[] steps,int n){
        w.Write(n);
        for(int i=0;i<n;i++){
            var r=steps[i];
            w.Write(r.age);w.Write(r.mask);w.Write(r.hits);w.Write(r.pose.floor);
            w.Write(r.pose.x);w.Write(r.pose.y);w.Write(r.pose.vy);
        }
    }
    static void Simulate(BinaryWriter w,Query q,int option,int[] tape){
        var d=q.now.movement;var b=MotionWorld.From(q.now.pose);
        var steps=new Forecast[120];
        Need((option==3)==(tape!=null),"replay status");
        int n=0;
        for(int i=0;i<(tape==null?steps.Length:tape.Length);i++){
            int key=option==0?q.direction:option==1?0:option==2?Aim(b.x,q.aim,d.air*.54f):tape[i];
            q.now.scene.world.Step(ref b,d,key);
            steps[n++]=new Forecast{age=i+1,pose=b,mask=key,hits=Contact(q,b,i+1)};
            if(b.floor>=0)break;
        }
        Write(w,steps,n);
    }
    // A separately compiled extension is permitted to see only this instant.
    static partial void Additional(Query q,BinaryWriter w);
    static void Present(BinaryWriter w,Query q){
        w.Write(q.tick);
        for(int j=0;j<3;j++)Simulate(w,q,j,null);
        using(var memory=new MemoryStream())using(var payload=new BinaryWriter(memory)){
            Additional(q,payload);
            payload.Flush();
            w.Write((int)memory.Length);w.Write(memory.ToArray());
        }
    }
    static int Run(BinaryReader r,BinaryWriter w){
        Need(Encoding.ASCII.GetString(r.ReadBytes(8))=="SGAPRTR1","header");
        int n=Count(r,1000000),rooms=Count(r,5000);
        var graphs=new Scene[rooms];
        for(int i=0;i<rooms;i++)graphs[i]=Terrain(r);
        foreach(var g in graphs)Graph(r,g);
        w.Write(Encoding.ASCII.GetBytes("SGAPRO01"));w.Write(n);
        int prevKey=0;
        var seen=new List<Query>();
        var model=new MotionFeedback();model.Reset();
        for(int i=0;i<n;i++){
            var sample=Pose(r,graphs,i);
            model.Observe(sample.pose,prevKey);sample.movement=model.Estimate();
            Dynamics(w,sample.movement);
            bool offer=r.ReadBoolean();
            w.Write(offer);
            if(offer){
                var q=Input(r,sample,i);
                Present(w,q);
                seen.Add(q);
            }
            // Previous input becomes usable on the next observation only.
            prevKey=sample.sent;
        }
        // Retrospective stream starts after every new decision is final.
        int size=Count(r,n);
        Need(size==seen.Count,"order count");
        w.Write(size);
        foreach(var q in seen){
            Need(r.ReadInt32()==q.tick,"label order");
            int length=Count(r,120);
            var tape=new int[length];
            for(int i=0;i<length;i++){
                int value=r.ReadInt32();
                Need((value&~59)==0&&(value&3)!=3,"motion action");
                tape[i]=value;
            }
            w.Write(q.tick);Simulate(w,q,3,tape);
        }
        Need(r.BaseStream.Position==r.BaseStream.Length,"trailing bytes");
        return size;
    }
    public static int Main(string[] args){
        try{
            Need(args.Length==2,"input/output");
            using(var r=new BinaryReader(File.OpenRead(args[0])))
            using(var w=new BinaryWriter(new FileStream(args[1],FileMode.CreateNew,FileAccess.Write))){
                int count=Run(r,w);
                Console.WriteLine("VERIFIED "+count+" positions");
            }
            return 0;
        }catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
    }
}
