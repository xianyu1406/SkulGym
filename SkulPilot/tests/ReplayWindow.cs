using System;
using System.Globalization;
using System.Text;
using System.IO;
using System.Diagnostics;
using SkulGym;
using D=SkulGym.MotionFeedback.Dynamics;

internal static class ReplayWindow {
    internal sealed class Scene {
        internal int room,version,tick;
        internal MotionWorld world;
    }
    internal sealed class Observed {
        internal MotorFrame state;
        internal int key,remaining;
        internal Scene scene;
        internal bool rising;
    }
    static void Need(bool x,string error){if(!x)throw new InvalidDataException(error);}
    static bool Finite(float x){return !Single.IsNaN(x)&&!Single.IsInfinity(x);}
    static float Number(BinaryReader r){float x=r.ReadSingle();Need(Finite(x),"nonfinite");return x;}
    static float[] Array4(BinaryReader r){
        int n=r.ReadInt32();Need(n>=0&&n<=25000,"segment count");
        var v=new float[n*4];for(int k=0;k<v.Length;k++)v[k]=Number(r);return v;
    }
    static Scene ReadScene(BinaryReader r){
        var s=new Scene{room=r.ReadInt32(),version=r.ReadInt32(),tick=r.ReadInt32()};
        int n=r.ReadInt32();Need(n>0&&n<=30000,"support bound");
        var floors=new MotionWorld.Deck[n];
        for(int i=0;i<n;i++){
            float a=Number(r),b=Number(r),y=Number(r);int f=r.ReadInt32();
            Need(a<=b&&f>=0&&f<8,"support order");
            floors[i]=new MotionWorld.Deck(a,b,y,(f&1)>0,(f&2)>0,(f&4)>0);
        }
        s.world=new MotionWorld(floors,Array4(r),Array4(r));return s;
    }
    static Observed Read(BinaryReader r,Scene[] worlds,int t){
        int tick=r.ReadInt32(),room=r.ReadInt32(),world=r.ReadInt32(),form=r.ReadInt32();
        int command=r.ReadInt32(),prior=r.ReadInt32(),support=r.ReadInt32(),look=r.ReadInt32();
        int spent=r.ReadInt32(),remaining=r.ReadInt32(),flags=r.ReadInt32();
        Need(tick==t&&world>=-1&&world<worlds.Length&&remaining>=-1&&flags>=0&&flags<64,"frame keys");
        Need(command>=0&&command<(1<<18)&&prior>=0&&prior<(1<<18),"button");
        var frame=new MotorFrame{
            tick=tick,room=room,form=form==0?null:form.ToString(CultureInfo.InvariantCulture),
            surface=support,heading=look,air=spent,held=prior,
            ground=(flags&1)!=0,valid=(flags&2)!=0,wall=(flags&4)!=0,
            ceiling=(flags&8)!=0,dashing=(flags&16)!=0,ready=(flags&32)!=0,
            x=Number(r),y=Number(r),vx=Number(r)/60f,vy=Number(r)/60f,width=Number(r),height=Number(r)};
        var scene=world<0?null:worlds[world];
        if(scene!=null)
            Need(scene.tick<=t&&scene.room==room&&support<scene.world.decks.Length,"unavailable geometry");
        return new Observed{state=frame,key=command,remaining=remaining,scene=scene,rising=(command&16)!=0&&(prior&16)==0};
    }
    static void Dynamics(BinaryWriter w,D d){
        w.Write(d.walk);w.Write(d.air);w.Write(d.launch);w.Write(d.g);w.Write(d.drop);w.Write(d.reach);
        w.Write(d.duration);w.Write(d.observedDash);w.Write(d.strides);w.Write(d.leaps);
    }
    static int Transition(Observed source,int prior){
        int k=source.key&3;
        if((source.key&16)!=0&&(prior&16)==0)k|=source.key&24;
        if((source.key&32)!=0&&(prior&32)==0)k|=32;
        return k;
    }

    static JointHorizon.Exposure Danger(BinaryReader b){
        return new JointHorizon.Exposure{x=Number(b),y=Number(b),vx=Number(b),vy=Number(b),w=Number(b),h=Number(b),
                 amount=Number(b),ux=Number(b),uy=Number(b),rx=Number(b),ry=Number(b),start=b.ReadInt32(),end=b.ReadInt32()};
    }
    static string Name(BinaryReader input){
        int n=input.ReadInt32();Need(n>=0&&n<=1024,"type");
        var arr=input.ReadBytes(n);Need(arr.Length==n,"short name");
        return new UTF8Encoding(false,true).GetString(arr);
    }
    static int Process(Stream tape,Stream result){
        int count=0;
        var reader=new BinaryReader(tape);var dst=new BinaryWriter(result);
        Need(Encoding.ASCII.GetString(reader.ReadBytes(8))=="SGWIN001","format");
        int n=reader.ReadInt32(),levels=reader.ReadInt32();
        Need(n>0&&n<=240000&&levels>0&&levels<=4000,"trace limits");
        var worlds=new Scene[levels];
        for(int i=0;i<levels;i++)worlds[i]=ReadScene(reader);
        int size=reader.ReadInt32();Need(size>0&&size<65536,"prior");
        var bank=ActivationHistory.Load(new MemoryStream(reader.ReadBytes(size)));
        dst.Write(Encoding.ASCII.GetBytes("SGWO001A"));dst.Write(n);dst.Write(Stopwatch.Frequency);
        var m=new MotionFeedback();m.Reset();
        var policy=new PursuitGate();var planner=new ArrivalWindow();var hazards=new JointHorizon();
        int previous=0;
        for(int i=0;i<n;i++){
            var point=Read(reader,worlds,i);var x=point.state;
            int version=reader.ReadInt32(),epoch=reader.ReadInt32(),actor=reader.ReadInt32();
            int events=reader.ReadInt32(),flags=reader.ReadInt32(),contacts=reader.ReadInt32();
            Need(flags>=0&&flags<512 && events>=0&&contacts>=0&&contacts<=80,"stage");
            if(point.scene!=null)Need(point.scene.version==version,"wrong active map");
            string type=Name(reader);
            float l=Number(reader),b=Number(reader),r=Number(reader),t=Number(reader),vx=Number(reader),vy=Number(reader);
            var target=new JointHorizon.Candidate{id=actor,x=.5f*(l+r),y=b,vx=vx/60f,vy=vy/60f,
                half=.5f*(r-l),height=t-b,hidden=(flags&128)!=0};
            hazards.Clear();
            for(int j=0;j<contacts;j++)hazards.Add(Danger(reader));
            m.Observe(x,previous);previous=point.key;
            var d=m.Estimate();
            var clock=new PursuitGate.Frame{
                tick=i,room=x.room,version=version,epoch=epoch,actor=actor,command=point.key,held=x.held,
                surface=x.surface,remaining=point.remaining,ground=x.ground,passable=(flags&1)!=0,visible=(flags&2)!=0,
                ready=x.valid,controllerChanged=(flags&4)!=0,active=(flags&8)!=0,events=events,form=x.form};
            long a=Stopwatch.GetTimestamp();
            var p=bank.Score((flags&16)!=0,type);
            var notice=policy.Advance(clock,p);
            long estimateCost=Stopwatch.GetTimestamp()-a;
            dst.Write(i);dst.Write((int)notice.state);dst.Write(notice.origin);dst.Write(notice.age);
            dst.Write(notice.kind);dst.Write(notice.newEdge);dst.Write(p.chance);dst.Write(p.count);
            dst.Write(estimateCost);
            Dynamics(dst,d);
            if(notice.state!=PursuitGate.Status.Offer)continue;
            count++;
            var body=MotionWorld.From(x);
            if(point.remaining>=0)body.airLeft=point.remaining;
            var context=new ArrivalWindow.Input{body=body,physics=d,kind=notice.kind,command=point.key,previous=x.held,
                probability=p.chance,counts=p.count,valid=x.valid,controllerChanged=clock.controllerChanged,evading=x.dashing,
                registered=(flags&64)!=0,hazardsKnown=(flags&32)!=0,reach=1.16f,target=target};
            MotionWorld map=point.scene==null?null:point.scene.world;
            long before=Stopwatch.GetTimestamp();
            var proposal=planner.Compare(context,map,hazards);
            long work=Stopwatch.GetTimestamp()-before;
            WindowJournal.Result(dst,proposal,work,planner);
        }
        Need(reader.BaseStream.Position==reader.BaseStream.Length,"trailing bytes");
        dst.Write(-1);dst.Write(count);dst.Flush();
        return count;
    }
    static int Main(string[] args){
        try{
            if(args.Length!=2)throw new ArgumentException("sample and output required");
            using(var input=File.OpenRead(args[0]))
            using(var output=File.Open(args[1],FileMode.CreateNew,FileAccess.Write)){
                Console.WriteLine("PASS eligibility and local pursuit "+Process(input,output));return 0;
            }
        }catch(Exception ex){Console.Error.WriteLine(ex.Message);return 1;}
    }
}
