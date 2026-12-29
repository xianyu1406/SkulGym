// No runtime access to a game or to later observations.
// Compile alongside the exact MotionWorld and MotionFeedback used by each measurement.
using System;
using System.Collections.Generic;
using System.IO;
using SkulGym;

internal static class CeilingSweep {
    const int END=1, BEGIN=2, ENVELOPE=4, ENTRY=8, PLANE=16;
    static int requireCount;
    static void Require(bool condition,string message){
        if(!condition)throw new InvalidDataException(message);
        requireCount++;
    }
    static float Blend(float x,float next,float progress){
        return x+(next-x)*Math.Max(0f,Math.Min(1f,progress));
    }
    static bool At(float x,float width,float low,float high){
        return x+width>low+.012f && x-width<high-.012f;
    }
    internal static int One(float x,float next,float width,float head,float freeHead,float dy,
                            float low,float high,float cut){
        if(dy<=0||head>cut+.022f||freeHead<cut-.017f)return 0;
        int flags=0;
        if(At(next,width,low,high))flags|=END;
        if(At(x,width,low,high))flags|=BEGIN;
        if(Math.Max(x,next)+width>low+.012f && Math.Min(x,next)-width<high-.012f)flags|=ENVELOPE;
        if(At(Blend(x,next,(cut-.017f-head)/dy),width,low,high))flags|=ENTRY;
        if(At(Blend(x,next,(cut-head)/dy),width,low,high))flags|=PLANE;
        Require((flags&ENVELOPE)!=0||flags==0,"envelope");
        return flags;
    }
    static void Test(){
        Require(One(0,0,.2f,0,.3f,.3f,-1,1,.1f)==31,"centre");
        Require(One(0,2,.2f,0,.3f,.3f,-1,1,.1f)==(BEGIN|ENVELOPE|ENTRY|PLANE),"leaving");
        Require(One(2,0,.2f,0,.3f,.3f,-1,1,.1f)==(END|ENVELOPE),"entering");
        Require(One(-2,2,.2f,0,.4f,.4f,-1,1,.2f)==(ENVELOPE|ENTRY|PLANE),"both outside");
        Require(One(2,2,.2f,0,.4f,.4f,-1,1,.2f)==0,"far");
        Require(One(0,0,.2f,0,.4f,.4f,-1,1,.5f)==0,"below");
        Require(One(0,0,.2f,.5f,.8f,.3f,-1,1,.1f)==0,"above");
        Require(One(0,0,.2f,.0f,.0f,.0f,-1,1,0)==0,"zero");
        Require(One(0,0,.2f,.0f,-.1f,-.1f,-1,1,0)==0,"falling");
        Require(One(0,0,.2f,0,.1f,.1f,-1,1,.115f)==31,"early contact tolerance");
        var random=new Random(32017);
        for(int i=0;i<20000;i++){
            float x=(float)random.NextDouble()*4-2;
            float next=x+(float)random.NextDouble()*.7f-.35f;
            float w=(float)random.NextDouble()*.5f+.1f;
            float gap=(float)random.NextDouble()*.26f-.03f;
            int a=One(x,next,w,0,.2f,.2f,-1,1,gap);
            int b=One(-x,-next,w,0,.2f,.2f,-1,1,gap);
            Require(a==b,"horizontal symmetry");
            if((a&(BEGIN|END))==(BEGIN|END))Require(a==31,"convex interval");
        }
    }
    static int Count(BinaryReader r,int max){
        int n=r.ReadInt32();Require(n>=0&&n<=max,"count");
        return n;
    }
    static void Study(string input,string output){
        using(var r=new BinaryReader(File.OpenRead(input)))
        using(var sink=new BinaryWriter(new FileStream(output,FileMode.CreateNew,FileAccess.Write))){
            Require(r.ReadInt32()==276830,"format");
            int groups=Count(r,1000),n=0;
            for(int block=0;block<groups;block++){
                var floors=new MotionWorld.Deck[Count(r,2000)];
                for(int i=0;i<floors.Length;i++){
                    float l=r.ReadSingle(),right=r.ReadSingle(),y=r.ReadSingle();
                    int flags=r.ReadInt32();
                    floors[i]=new MotionWorld.Deck(l,right,y,(flags&1)!=0,(flags&2)!=0,(flags&4)!=0);
                }
                float[] strata=new float[Count(r,20000)*4];
                var walls=new List<float>();
                for(int k=0;k<strata.Length;k+=4){
                    for(int i=0;i<4;i++)strata[k+i]=r.ReadSingle();
                    if(strata[k+3]==3)for(int i=0;i<4;i++)walls.Add(strata[k+i]);
                }
                var original=new MotionWorld(floors,strata,null);
                var open=new MotionWorld(floors,walls.ToArray(),null);
                int steps=Count(r,100000);
                for(int i=0;i<steps;i++){
                    int t=r.ReadInt32();
                    var m=new MotorFrame{x=r.ReadSingle(),y=r.ReadSingle(),vy=r.ReadSingle()/60f,width=r.ReadSingle(),height=r.ReadSingle(),
                        surface=r.ReadInt32(),ground=r.ReadBoolean(),ready=r.ReadBoolean(),air=r.ReadInt32(),heading=r.ReadInt32()};
                    int key=r.ReadInt32();
                    Require(!m.ground||(m.surface>=0&&m.surface<floors.Length),"floor index");
                    var d=MotionFeedback.Dynamics.Default;
                    var pose=MotionWorld.From(m);
                    var baseStep=pose;
                    var clear=pose;
                    original.Step(ref baseStep,d,key);
                    open.Step(ref clear,d,key);
                    Require(baseStep.x==clear.x,"same horizontal command");
                    int flags=0,caps=0;
                    for(int j=0;j<strata.Length;j+=4){
                        if(strata[j+3]!=-1)continue;
                        float low=strata[j],high=strata[j+1],cut=strata[j+2];
                        int value=One(pose.x,clear.x,pose.width,pose.y+pose.height,clear.y+pose.height,clear.vy,
                                      low,high,cut);
                        flags|=value;
                        if(value!=0)caps++;
                    }
                    Require(baseStep.ceiling==((flags&END)!=0),"reference end check");
                    sink.Write(t);sink.Write(flags);sink.Write(caps);sink.Write(clear.x);sink.Write(clear.y);
                    sink.Write(clear.vy);sink.Write(baseStep.y);sink.Write(baseStep.ceiling);
                    sink.Write(baseStep.launched);sink.Write(baseStep.wall);
                    n++;
                }
            }
            Require(r.BaseStream.Position==r.BaseStream.Length,"full input");
            Console.WriteLine("controls "+n+" groups "+groups+" checks "+requireCount);
        }
    }
    public static void Main(string[] args){
        if(args.Length==0){Test();Console.WriteLine("PASS "+requireCount);}
        else if(args.Length==2)Study(args[0],args[1]);
        else throw new ArgumentException("expected trace and output");
    }
}
