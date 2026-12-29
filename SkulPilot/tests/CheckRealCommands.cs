using System;
using System.IO;
using System.Text;
using SkulGym;
using Agent=SkulGym.JointHorizon;
using Body=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;

// Read the actual control suffix only after the live proposal was recorded.
// This diagnostic tool has no reference to the game or any controller.
internal static class CheckRealCommands {
    struct Frame {
        internal bool exists;
        internal Body pose;
    }
    static void Need(bool ok,string why){if(!ok)throw new InvalidDataException(why);}
    static bool Finite(float v){return !Single.IsNaN(v)&&!Single.IsInfinity(v);}
    static Frame[] Poses(BinaryReader r,int n){
        Frame[] frames=new Frame[n];
        Need(Encoding.ASCII.GetString(r.ReadBytes(8))=="SGPOSE01"&&r.ReadInt32()==n,"pose header");
        int last=-1;
        for(;;){
            int t=r.ReadInt32();
            if(t==-1)break;
            Need(t>last&&t<n,"pose order");
            last=t;
            var body=new Body{x=r.ReadSingle(),y=r.ReadSingle(),width=r.ReadSingle(),height=r.ReadSingle(),floor=r.ReadInt32()};
            Need(body.floor>=-1&&body.width>0&&body.height>0&&Finite(body.x+body.y+body.width+body.height),"shape");
            frames[t]=new Frame{exists=true,pose=body};
        }
        Need(r.BaseStream.Position==r.BaseStream.Length,"pose tail");
        return frames;
    }
    static int Movement(int previous,int actual){
        int move=actual&59;
        // Down state persists, jump and dash reflect rising edges only.
        return move&~(previous&(16|32));
    }
    static int BodyFlags(Body b){return (b.wall?1:0)|(b.ceiling?2:0)|(b.boosted?4:0)|(b.launched?8:0)|(b.dropped?16:0);}
    static int Hits(Agent a,Body b,int tick){
        int kind=0;
        for(int j=0;j<a.hazardCount;j++){
            var h=a.hazards[j];
            if(h.Contains(b,tick))return 3;
            if(kind!=0||tick>=h.start&&tick<=h.end)continue;
            h.start=0;h.end=Agent.Horizon;
            if(h.Contains(b,tick))kind|=2;
        }
        return kind;
    }
    static void State(BinaryWriter output,MotionWorld world,Agent a,Body b,int age){
        Need(Finite(b.x+b.y),"pose");
        output.Write(b.x);output.Write(b.y);output.Write(b.floor);
        output.Write((byte)BodyFlags(b));output.Write((byte)Hits(a,b,age));
        output.Write((byte)(world.Exposed(b)||(b.floor>=0&&world.decks[b.floor].harm)?1:0));
    }
    static void Sequence(BinaryWriter output,MotionWorld w,Agent a,Agent.Context s,int t,int prior,int[] keys,Frame[] observed){
        var b=s.body;var defaultPose=s.body;var normal=D.Default;
        int last=Math.Min(Agent.Horizon,keys.Length-1-t);
        output.Write(t);output.Write(last);output.Write(a.hazardCount);
        for(int i=1;i<=last;i++){
            int age=t+i;int key=keys[age-1];int mask=Movement(prior,key);
            w.Step(ref b,s.dynamics,mask,1);w.Step(ref defaultPose,normal,mask,1);
            prior=key;
            output.Write((byte)mask);
            State(output,w,a,b,i);State(output,w,a,defaultPose,i);
            var f=observed[age];
            // An actual future pose can be missing. It never feeds either rollout.
            output.Write((byte)(f.exists?Hits(a,f.pose,i):255));
        }
    }
    static int Run(Stream input,Stream commands,Stream positions,Stream report){
        var model=new Agent();MotionWorld w=null;
        int scenes=0,count=0,last=-1,room=0,version=0;
        Need(commands.Length>0&&commands.Length<=192000&&commands.Length%4==0,"control tape");
        int n=(int)(commands.Length/4);
        using(var source=new BinaryReader(input))
        using(var controls=new BinaryReader(commands))
        using(var coordinates=new BinaryReader(positions))
        using(var output=new BinaryWriter(report)){
            var keys=new int[n];
            for(int i=0;i<n;i++){keys[i]=controls.ReadInt32();Need(keys[i]>=0&&keys[i]<16384,"unknown input");}
            var frames=Poses(coordinates,n);
            Need(Encoding.ASCII.GetString(source.ReadBytes(8))=="SGJOIN01"&&source.ReadInt32()==Agent.Horizon&&source.ReadInt64()>0,"clock");
            output.Write(Encoding.ASCII.GetBytes("SGFUTR01"));output.Write(n);output.Write(Agent.Horizon);
            for(;;){
                int type=source.ReadByte();
                if(type==0){
                    Need(source.ReadInt32()==scenes&&source.ReadInt32()==count&&source.ReadInt32()==last&&input.Position==input.Length,"closure");
                    output.Write(-1);output.Write(count);output.Write(last);return count;
                }
                if(type==1){
                    room=source.ReadInt32();version=source.ReadInt32();w=CheckJointTape.ReadWorld(source);scenes++;continue;
                }
                Need(type==2&&w!=null,"event");
                int tick=source.ReadInt32();
                Need(tick>last&&tick<n&&source.ReadInt32()==room&&source.ReadInt32()==version,"clock order");
                count++;last=tick;
                string form=source.ReadString();int previous=source.ReadInt32(),chosen=source.ReadInt32();
                Need(form.Length>0&&(tick==0||previous==keys[tick-1]),"historical action");
                var s=CheckJointTape.Context(source,model);
                Need(source.ReadInt64()>=0&&chosen>=0&&chosen<model.targetCount,"score");
                var live=model.Propose(s,w,chosen);
                CheckJointTape.Verify(source,live);
                Need(live.valid,"failed prediction");
                Sequence(output,w,model,s,tick,previous,keys,frames);
            }
        }
    }
    static void Tests(){
        Need(Movement(16,18)==2&&Movement(0,18)==18&&Movement(32,33)==1,"edge");
        Need(Movement(0,66)==2&&Movement(0,24)==24,"isolation");
        var model=new Agent();
        var origin=new Body{x=0,y=0,width=.2f,height=1,airLeft=1,facing=1,floor=0,canDash=true,ignore=-1};
        model.Add(new Agent.Exposure{x=0,y=.5f,w=.1f,h=.1f,start=4,end=6});
        Need(Hits(model,origin,2)==2&&Hits(model,origin,5)==3&&Hits(model,origin,17)==2,"eligibility");
        var away=origin;away.x=6;
        Need(Hits(model,away,5)==0,"out of range");
        var test=new MotionWorld(new[]{new MotionWorld.Deck(-12,12,0)},null,null);
        var drive=D.Default;drive.walk=.10f;
        var state=new Agent.Context{body=origin,dynamics=drive,canJump=true,health=100,reach=1.1f};
        var frames=new Frame[40];
        var keys=new int[40];for(int i=0;i<40;i++)keys[i]=2;
        var one=new MemoryStream();var two=new MemoryStream();
        Sequence(new BinaryWriter(one),test,model,state,0,0,keys,frames);
        for(int i=0;i<40;i++)frames[i]=new Frame{exists=true,pose=away};
        Sequence(new BinaryWriter(two),test,model,state,0,0,keys,frames);
        var a=one.ToArray();var b=two.ToArray();
        Need(a.Length==12+32*22&&b.Length==a.Length,"payload");
        for(int t=0;t<22;t++){
            int k=12+t*32;
            for(int j=0;j<31;j++)Need(a[k+j]==b[k+j],"observed suffix leakage");
            Need(a[k+31]==255&&b[k+31]==0,"visibility");
            Need(BitConverter.ToSingle(a,k+1)>BitConverter.ToSingle(a,k+16),"default vs observed");
        }
        Console.WriteLine("PASS movement edges, timed geometry, independent rollouts, no pose leakage");
    }
    static int Main(string[] args){
        try{
            if(args.Length==0){Tests();return 0;}
            if(args.Length!=4)throw new ArgumentException("joint tape, actions, observed poses, output");
            using(var f=File.OpenRead(args[0]))
            using(var g=File.OpenRead(args[1]))
            using(var h=File.OpenRead(args[2]))
            using(var q=new FileStream(args[3],FileMode.CreateNew,FileAccess.Write)){
                int n=Run(f,g,h,q);
                Console.WriteLine("PASS same-input diagnostics "+n);
            }
            return 0;
        }catch(Exception ex){Console.Error.WriteLine(ex.Message);return 1;}
    }
}
