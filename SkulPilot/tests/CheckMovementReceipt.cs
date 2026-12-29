using System;
using System.IO;
using System.Text;
using Gate=SkulGym.MovementReceipt;
using Frame=SkulGym.MovementReceipt.Observation;
using End=SkulGym.MovementReceipt.End;

internal static class CheckMovementReceipt {
    static int tests;
    static void Check(bool value,string why){
        tests++;
        if(!value)throw new InvalidDataException(why);
    }
    static Frame At(int t){
        return new Frame{tick=t,age=t,room=3,graph=2,form="example",actor=-21,generation=7,executed=12,
            floor=3,goal=1,source=3,target=2,operation=1,focus=-472,
            readable=true,grounded=true,requested=true,guided=true,canStart=t>=4,
            press=t==0,priorReleased=t!=1,quiet=t!=0,wasSubmitted=t==0,issued=t==0?16:0,held=t==1?16:0};
    }
    static End Trigger(Frame extra){
        var gate=new Gate();
        Check(gate.Observe(At(0)).began,"initial command");
        return gate.Observe(extra).reason;
    }
    static void Tests(){
        Frame p=At(1);p.executed++;
        Check(Trigger(p)==End.Applied,"confirmed action");
        p=At(1);p.held=0;Check(Trigger(p)==End.BadReadback,"changed controls");
        p=At(1);p.form="other";Check(Trigger(p)==End.Discontinuous,"form");
        p=At(1);p.grounded=false;Check(Trigger(p)==End.LeftOrigin,"floor");
        p=At(1);p.goal=4;Check(Trigger(p)==End.ChangedGoal,"goal");
        p=At(1);p.focus=18;Check(Trigger(p)==End.ChangedGoal,"actor");
        p=At(1);p.requested=false;Check(Trigger(p)==End.NoOwner,"request");
        p=At(1);p.quiet=false;Check(Trigger(p)==End.OtherAction,"defense");
        p=At(1);p.canStart=true;Check(Trigger(p)==End.None,"held");
        p=At(2);Check(Trigger(p)==End.Discontinuous,"clock");
        for(int j=2;j<=26;j++){
            var g=new Gate();int offers=0;
            for(int i=0;i<=35;i++){
                var f=At(i);f.canStart=i>=j;
                var v=g.Observe(f);
                if(v.reason==End.Reconsider){Check(j==i&&v.prior==0,"first available");offers++;}
            }
            Check(offers==(j<=24?1:0),"single response");
        }
        var c=new Gate();p=At(0);p.wasSubmitted=false;
        Check(!c.Observe(p).began&&!c.Pending,"unissued");
        c.Observe(At(0));c.Clear();Check(!c.Pending,"reset");
        Console.WriteLine("PASS "+tests+" checks");
    }
    static void Signal(BinaryWriter w,int source,int at,End status){
        w.Write(source);w.Write(at);w.Write((int)status);
    }
    static int Replay(BinaryReader f,BinaryWriter w){
        Check(Encoding.ASCII.GetString(f.ReadBytes(8))=="SGOFFER1","format");
        int n=f.ReadInt32(),count=f.ReadInt32();
        Check(n>=1&&n<=1000000&&count>=1&&count<=1000,"size");
        string[] form=new string[count];
        for(int i=0;i<count;i++)form[i]=i.ToString(System.Globalization.CultureInfo.InvariantCulture);
        var gate=new Gate();int opened=0,closed=0,ready=0;
        w.Write(Encoding.ASCII.GetBytes("SGOFFER2"));
        for(int i=0;i<n;i++){
            var q=new Frame{tick=f.ReadInt32(),room=f.ReadInt32(),graph=f.ReadInt32(),actor=f.ReadInt32(),
                form=form[f.ReadInt32()],generation=f.ReadInt32(),floor=f.ReadInt32(),goal=f.ReadInt32(),
                source=f.ReadInt32(),target=f.ReadInt32(),operation=f.ReadInt32(),focus=f.ReadInt32(),
                executed=f.ReadInt32(),held=f.ReadInt32(),issued=f.ReadInt32(),age=f.ReadInt32()};
            int bits=f.ReadInt32();
            Check(i==q.tick&&bits>=0&&bits<1024,"record");
            q.readable=(bits&1)!=0;q.grounded=(bits&2)!=0;q.requested=(bits&4)!=0;q.guided=(bits&8)!=0;
            q.changedPlan=(bits&16)!=0;q.canStart=(bits&32)!=0;q.quiet=(bits&64)!=0;q.press=(bits&128)!=0;
            q.priorReleased=(bits&256)!=0;q.wasSubmitted=(bits&512)!=0;
            var v=gate.Observe(q);
            if(v.reason!=End.None){
                Signal(w,v.prior,i,v.reason);closed++;
                if(v.reason==End.Reconsider)ready++;
            }
            if(v.began)opened++;
        }
        if(gate.Pending){Signal(w,gate.Origin,n,End.EndOfTrace);closed++;}
        Check(opened==closed&&f.BaseStream.Position==f.BaseStream.Length,"unbalanced");
        w.Write(-1);w.Write(opened);w.Write(ready);
        return ready;
    }
    public static int Main(string[] args){
        try{
            if(args.Length==0){Tests();return 0;}
            Check(args.Length==2,"arguments");
            using(var f=new BinaryReader(File.OpenRead(args[0])))
            using(var w=new BinaryWriter(new FileStream(args[1],FileMode.CreateNew,FileAccess.Write))){
                Console.WriteLine("opportunities "+Replay(f,w));
            }
            return 0;
        }catch(Exception ex){Console.Error.WriteLine(ex.Message);return 1;}
    }
}
