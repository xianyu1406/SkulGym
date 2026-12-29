// Per-step predictions from the recorded physical model. With no game, UI,
// names, timing calls or policy, the binary is also usable in a local test.
using System;
using System.IO;
using System.Text;
using System.Globalization;
using SkulGym;
using Body=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;

internal static class ReplayFlight {
    const int Limit=88;
    sealed class Scene {
        internal int room,version,tick;
        internal MotionWorld world;
    }
    sealed class Observed {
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
    static void Integrate(BinaryWriter w,Observed[] sequence,int pos,D d,bool observed){
        var first=sequence[pos];var world=first.scene.world;
        var b=MotionWorld.From(first.state);
        if(first.remaining>=0)b.airLeft=first.remaining;
        int basic=first.key&3;
        for(int j=0;j<Limit;j++){
            // Open-loop prediction at j=0 uses only the initial command.
            // Only the explicitly marked replay may read later commands.
            int k=j==0?Transition(first,first.state.held):basic;
            if(j>0&&observed&&pos+j<sequence.Length)
                k=Transition(sequence[pos+j],sequence[pos+j-1].key);
            world.Step(ref b,d,k);
            int marks=(b.wall?1:0)|(b.ceiling?2:0)|(b.launched?4:0)|(b.dropped?8:0)|(b.boosted?16:0)|
                       (world.Exposed(b)||b.floor>=0&&world.decks[b.floor].harm?32:0);
            Need(Finite(b.x)&&Finite(b.y)&&Finite(b.vy),"path");
            w.Write(b.x);w.Write(b.y);w.Write(b.vy);w.Write(b.floor);w.Write(marks);
        }
    }
    static int Evaluate(Stream input,Stream output){
        var r=new BinaryReader(input);var writer=new BinaryWriter(output);
        Need(Encoding.ASCII.GetString(r.ReadBytes(8))=="SGAIR003","type");
        int n=r.ReadInt32(),count=r.ReadInt32();Need(n>0&&n<=300000&&count>=0&&count<=4000,"size");
        var levels=new Scene[count];for(int i=0;i<count;i++)levels[i]=ReadScene(r);
        var obs=new Observed[n];for(int i=0;i<n;i++)obs[i]=Read(r,levels,i);
        Need(r.BaseStream.Position==r.BaseStream.Length,"trailing data");
        writer.Write(Encoding.ASCII.GetBytes("SGOUT003"));writer.Write(Limit);writer.Write(n);
        var physics=new MotionFeedback();physics.Reset();
        int runs=0;
        for(int i=0;i<n;i++){
            var current=obs[i];var a=current.state;
            physics.Observe(a,i==0?0:obs[i-1].key);
            var d=physics.Estimate();writer.Write(i);Dynamics(writer,d);
            int reason=!current.rising?0:!a.valid?1:current.scene==null?2:a.ground&&a.surface<0?3:4;
            writer.Write(reason);
            if(reason!=4)continue;
            Integrate(writer,obs,i,D.Default,false);
            Integrate(writer,obs,i,d,false);
            Integrate(writer,obs,i,d,true);
            runs++;
        }
        writer.Write(-1);writer.Write(runs);writer.Flush();
        return runs;
    }
    static void SelfTest(){
        var surface=new MotionWorld.Deck(-10,10,0,true);
        var lower=new MotionWorld.Deck(-10,10,-2);
        var world=new MotionWorld(new[]{surface,lower},null,null);
        var fact=new Observed{key=24,remaining=1,scene=new Scene{world=world},
            state=new MotorFrame{valid=true,ground=true,surface=0,width=.25f,height=1f,heading=1,form="demo"}};
        var memory=new MemoryStream();var w=new BinaryWriter(memory);
        Integrate(w,new[]{fact},0,D.Default,false);
        Need(memory.Length==20*Limit,"path size");
        var r=new BinaryReader(memory);memory.Position=0;
        int first=-1;
        for(int i=0;i<Limit;i++){
            r.ReadSingle();r.ReadSingle();r.ReadSingle();int floor=r.ReadInt32(),flags=r.ReadInt32();
            if(i==0)Need((flags&8)>0&&floor<0,"pass through deck");
            if(first<0&&floor>=0)first=floor;
        }
        Need(first==1&&Transition(fact,16)==0,"drop and edge");
        Console.WriteLine("PASS structure, edge and lower support");
    }
    public static int Main(string[] args){
        try{
            if(args.Length==0){SelfTest();return 0;}
            if(args.Length!=2)throw new ArgumentException("input output");
            using(var source=File.OpenRead(args[0]))
            using(var target=new FileStream(args[1],FileMode.CreateNew,FileAccess.Write))
                Console.WriteLine("PASS projected flights "+Evaluate(source,target));
            return 0;
        }catch(Exception ex){Console.Error.WriteLine(ex.Message);return 1;}
    }
}
