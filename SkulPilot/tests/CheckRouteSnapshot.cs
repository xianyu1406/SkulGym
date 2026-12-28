using System;
using System.IO;
using System.Security.Cryptography;
using SkulGym;
using Deck=SkulGym.MotionWorld.Deck;
using Body=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;
using Link=SkulGym.ContactPlanner.Link;

namespace SkulGym {
    // Construct state that depends on an already checked movement history.
    internal sealed partial class ContactPlanner {
        internal void SeedTestEvidence(Body b,D d) {
            history.Bind(b,d);
            history.Takeoff(1,1);
            history.Result(1,0,5,false,true);
            priorGoal=3;lastFloor=0;priorX=b.x;
            prefix[1]=true;
        }
    }
}
class CheckRouteSnapshot {
    static int count;
    static void Require(bool ok,string what){
        count++;
        if(!ok)throw new InvalidDataException("assertion "+count+" "+what);
    }
    static void Reject(Action action,string name){
        try{action();}
        catch(InvalidDataException){count++;return;}
        catch(InvalidOperationException){count++;return;}
        catch(EndOfStreamException){count++;return;}
        catch(ArgumentException){count++;return;}
        throw new Exception("expected rejection "+name);
    }
    static ReplayRoute.Receipt Read(byte[] data,int source=0) {
        using(var m=new MemoryStream(data,false))return ReplayRoute.Load(m,source);
    }
    static void Both(RouteCheckpoint w,int tick,ContactPlanner p,Body b,int goal,float gx,D d) {
        w.Before(tick,3,1,p,b,goal,gx,d);
        var again=p.Fork(true);
        var alternative=p.Fork(false);
        var result=p.Solve(b,goal,gx,d);
        var check=again.Solve(b,goal,gx,d);
        var off=alternative.Solve(b,goal,gx,d);
        Require(result.Equals(check),"original unchanged");
        w.After(p,result,again,check,alternative,off);
    }
    static Body Pose(float x){return new Body{floor=0,ignore=-1,x=x,width=.25f,height=1,airLeft=1};}
    static ContactPlanner Trial(float x,int facing) {
        float landing=x+3*facing;
        var a=new[]{new Deck(x-2,x+2,0),new Deck(x-.6f,x+.6f,.5f,true,true),
            new Deck(landing-1,landing+1,2,true),new Deck(x-1,x+1,4,true)};
        var links=new[]{new[]{new Link(0,1,1,x,x,0,0),new Link(0,2,1,x+facing,landing,14,1)},
            new[]{new Link(1,3,4,x,x,0,0)},new[]{new Link(2,3,1,landing,x,0,0)},new Link[0]};
        var scene=new MotionWorld(a,new[]{x-7,x+7,13f,-1f,-2f,20f,x+8,3f},new[]{x-30f,-1f,x-29f,1f});
        var p=new ContactPlanner(scene,links);
        p.handoff.Begin(0,1,3,3,0);p.handoff.Advance(1,true,0,true);
        return p;
    }
    static byte[] Examples(bool trained=false) {
        var m=new MemoryStream();int k=0;
        using(var w=new RouteCheckpoint(m,RouteCheckpoint.Synthetic)){
            foreach(float x in new[]{0f,7.5f,-11f,100f})foreach(int side in new[]{1,-1}) {
                var p=Trial(x,side);var b=Pose(x);var d=D.Default;
                if(trained)d.Calibrate(new[]{0f,.3f,.62f,.83f,1.12f,1.29f,1.44f,1.6f},5);
                Both(w,k++,p,b,3,x,d);
                p.SeedTestEvidence(b,d);
                p.handoff.Begin(3,2,1,3,0);p.handoff.Advance(4,true,0,true);
                b.extra=new[]{.04f,.01f};b.extraAt=1;
                Both(w,k++,p,b,3,x+.1f,d);
                d.air*=1.06f;d.walk*=.89f;if(!trained)d.duration++;d.observedDash=3;b.height=1.08f;
                Both(w,k++,p,b,3,x-.3f,d);
                p.ChangeActor();Both(w,k++,p,b,2,x+3*side,d);
            }
        }
        var data=m.ToArray();var q=Read(data);
        Require(q.Complete&&q.rows.Count==32,"matched graph records");
        for(int j=0;j<q.rows.Count;j+=4){
            Require(q.rows[j].actual.first.edge.target==2&&q.rows[j].off.first.edge.target==1,"sensitive handoff");
            Require(q.rows[j+1].marks==2,"evidence");
            Require(q.rows[j+3].marks==0,"new actor");
        }
        return data;
    }
    static ContactPlanner Empty(int many) {
        var graph=new[]{new Link[many],new Link[0]};
        for(int i=0;i<many;i++)graph[0][i]=new Link(0,0,-1,0,0,0,i);
        var world=new MotionWorld(new[]{new Deck(-1,1,0),new Deck(3,6,8)},null,null);
        return new ContactPlanner(world,graph);
    }
    static void Bounds(){
        foreach(int n in new[]{0,258,26}){
            int size=n==26?7500:0;
            var p=Empty(size);var m=new MemoryStream();
            using(var w=new RouteCheckpoint(m,0)){
                for(int i=0;i<n;i++)Both(w,i,p,Pose(0),1,4,D.Default);
            }
            var data=m.ToArray();var q=Read(data);
            Require(data.Length<=RouteCheckpoint.MaxFile,"file cap");
            Require(!q.Complete&&q.attempts==n,"unobserved not certified");
            if(n==258)Require(q.skipped==2&&q.rows.Count==256,"row cap");
            if(n==26)Require(q.skipped>0&&q.rows.Count>0,"byte cap");
        }
        var large=Empty(10000);
        var buf=new MemoryStream();
        using(var w=new RouteCheckpoint(buf,0)){
            Both(w,0,large,Pose(0),1,4,D.Default);
            Both(w,1,Empty(0),Pose(0),1,4,D.Default);
        }
        var result=Read(buf.ToArray());
        Require(result.skipped==1&&result.rows.Count==1&&!result.Complete,"oversized row and recovery");
    }
    static void Invalid(byte[] data) {
        Reject(()=>Read(data,2),"origin");
        foreach(int k in new[]{0,8,12,19,161,data.Length-32,data.Length-28,data.Length-21}){
            var p=(byte[])data.Clone();p[k]^=1;
            Reject(()=>Read(p),"damaged header or record");
        }
        foreach(int n in new[]{0,8,44,308,data.Length-1,data.Length+1}){
            var p=new byte[n];Array.Copy(data,p,Math.Min(n,data.Length));
            Reject(()=>Read(p),"bounds");
        }
        int len=BitConverter.ToInt32(data,12);
        byte[] payload=new byte[len];
        Buffer.BlockCopy(data,16,payload,0,len);
        payload[len-1]^=1;
        Reject(()=>ReplayRoute.ReadOne(payload,0,0),"changed result or counter");
        Buffer.BlockCopy(data,16,payload,0,len);
        Buffer.BlockCopy(BitConverter.GetBytes(float.NaN),0,payload,24,4);
        Reject(()=>ReplayRoute.ReadOne(payload,0,0),"goal coordinate");
        var p0=Empty(0);var cmd=Pose(0);var d=D.Default;
        var log=new RouteCheckpoint(new MemoryStream(),0);
        var blank=new ContactPlanner.Plan();
        Reject(()=>log.After(p0,blank,p0,blank,p0,blank),"without opening");
        log.Before(1,1,1,p0,cmd,1,5,d);
        Reject(()=>log.Before(2,1,1,p0,cmd,1,5,d),"twice");
        Reject(()=>log.Dispose(),"unfinished observation");
    }
    static int Main(string[] args){
        var bytes=Examples();Bounds();Invalid(bytes);
        var learned=Examples(true);Invalid(learned);
        if(args.Length>0)using(var f=new FileStream(args[0],FileMode.CreateNew))f.Write(bytes,0,bytes.Length);
        if(args.Length>1)using(var f=new FileStream(args[1],FileMode.CreateNew))f.Write(learned,0,learned.Length);
        Console.WriteLine("checks "+count+" examples 64 bytes "+bytes.Length+" with curves "+learned.Length);
        return 0;
    }
}
