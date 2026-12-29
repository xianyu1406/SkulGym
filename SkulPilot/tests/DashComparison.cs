// Same input and unchanged options. Change the first simulated dash's
// travel direction only. No Unity dependencies, controls or snapshots.
using System;
using System.IO;
using System.Text;
using SkulGym;
using H=SkulGym.JointHorizon;
using W=SkulGym.MotionWorld;
using D=SkulGym.MotionFeedback.Dynamics;

internal static class DashComparison {
    static void Need(bool ok,string message){
        if(!ok)throw new InvalidDataException(message);
    }
    static int Compare(BinaryReader r,BinaryWriter output){
        Need(Encoding.ASCII.GetString(r.ReadBytes(8))=="SGJOIN01"&&r.ReadInt32()==H.Horizon&&r.ReadInt64()>0,"joint header");
        output.Write(Encoding.ASCII.GetBytes("SGSIDE01"));
        var agent=new H();
        W world=null;
        int room=0,version=0,maps=0,count=0,last=-1,changed=0,differ=0;
        for(;;){
            int kind=r.ReadByte();
            if(kind==0){
                Need(r.ReadInt32()==maps&&r.ReadInt32()==count&&r.ReadInt32()==last&&
                     r.BaseStream.Position==r.BaseStream.Length,"incomplete");
                output.Write(-1);output.Write(count);output.Write(changed);output.Write(differ);
                return count;
            }
            if(kind==1){
                room=r.ReadInt32();version=r.ReadInt32();
                world=CheckJointTape.ReadWorld(r);
                maps++;
                continue;
            }
            Need(kind==2&&world!=null,"record or scene");
            int tick=r.ReadInt32();
            Need(tick>last&&r.ReadInt32()==room&&r.ReadInt32()==version,"clock");
            last=tick;count++;
            r.ReadString();
            int held=r.ReadInt32(),selected=r.ReadInt32();
            var state=CheckJointTape.Context(r,agent);
            Need(r.ReadInt64()>=0&&selected>=0&&selected<agent.targetCount,"incumbent");
            int side=MotionFeedback.Sign(held);
            bool offer=state.body.canDash&&state.body.dashLeft==0&&Math.Abs(state.body.facing)==1;
            bool turn=offer&&side!=0&&side!=state.body.facing;
            agent.launches=agent.changes=agent.heldSide=0;
            var before=agent.Propose(state,world,selected);
            CheckJointTape.Verify(r,before);
            Need(before.valid&&agent.changes==0&&agent.launches==(offer?3:0),"original availability");
            int visits=agent.launches;
            agent.launches=agent.changes=0;
            agent.heldSide=side;
            var after=agent.Propose(state,world,selected);
            Need(after.valid&&before.calls==after.calls&&agent.launches==visits,"option/evaluation change");
            Need(agent.changes==(turn?3:0),"first heading");
            bool different=!before.Equals(after);
            if(!turn)Need(!different,"off-target effect");
            if(turn)changed++;
            if(different)differ++;
            output.Write(tick);output.Write(room);output.Write(version);
            output.Write(held);output.Write(selected);output.Write(visits);output.Write(agent.changes);
            output.Write(different);
            JointTape.Result(output,before);
            JointTape.Result(output,after);
        }
    }
    static void Check(){
        W scene=new W(new[]{new W.Deck(-50,50,0,true)},new float[0],new float[0]);
        var frame=new W.Body{x=0,y=0,width=.25f,height=1,facing=1,floor=0,canDash=true,ignore=-1};
        var d=new D{walk=.08f,air=.07f,launch=.33f,duration=12,g=.025f,drop=.4f,reach=3};
        int tests=0;
        foreach(int initial in new[]{-1,1})foreach(int side in new[]{-1,0,1})
        foreach(int first in new[]{0,1,2,16,32,33,34}){
            var a=frame;a.facing=initial;
            var b=a;var c=a;
            scene.Step(ref a,d,first);
            scene.Step(ref b,d,first,1,side);
            bool changed=(first&32)!=0&&side!=0&&side!=initial;
            if(changed)Need(a.x==-b.x&&a.x!=0&&a.facing==b.facing&&a.boosted&&b.boosted,"wrong axis");
            else Need(a.Equals(b),"unexpected motion");
            scene.Step(ref c,d,first,1,0);
            Need(a.Equals(c),"replay mismatch");
            for(int i=0;i<18;i++){
                int key=i==6?33:1;
                scene.Step(ref a,d,key);
                scene.Step(ref b,d,key);
                if(!changed)Need(a.Equals(b),"later launch");
            }
            tests++;
        }
        Console.WriteLine("PASS "+tests+" motion pairs");
    }
    public static int Main(string[] args){
        try{
            if(args.Length==0){Check();return 0;}
            Need(args.Length==2,"two files");
            using(var reader=new BinaryReader(File.OpenRead(args[0])))
            using(var writer=new BinaryWriter(new FileStream(args[1],FileMode.CreateNew,FileAccess.Write))){
                int n=Compare(reader,writer);
                Console.WriteLine("PASS exact original "+n);
            }
            return 0;
        }catch(Exception ex){Console.Error.WriteLine(ex.Message);return 1;}
    }
}
