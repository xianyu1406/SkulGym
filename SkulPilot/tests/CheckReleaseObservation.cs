// Offline-only replay of all release observations. The caller must reconstruct
// the old movement from the independent steering log and the hazards from
// the normal threat observer. The solver state comes from the original query.
using System;
using System.IO;
using System.Text;
using SkulGym;
using H=SkulGym.JointHorizon;
using C=SkulGym.ContactPlanner;
using P=SkulGym.ReleaseAssessment;
using W=SkulGym.MotionWorld;

namespace SkulGym {
    internal sealed partial class ContactPlanner {
        internal MotionWorld ForRelease {get{return scene;}}
    }
}

internal static class CheckReleaseObservation {
    static int tests;
    static void Need(bool x,string why){if(!x)throw new InvalidDataException(why);tests++;}
    static float F(BinaryReader r){
        float x=r.ReadSingle();
        Need(!float.IsInfinity(x)&&!float.IsNaN(x),"measurement");return x;
    }
    static H Risks(BinaryReader r,int n){
        Need(n>=-1&&n<=H.MaxDanger,"risk count");
        if(n<0)return null;
        var model=new H();
        for(int j=0;j<n;j++){
            model.Add(new H.Exposure{x=F(r),y=F(r),vx=F(r),vy=F(r),w=F(r),h=F(r),amount=F(r),
                ux=F(r),uy=F(r),rx=F(r),ry=F(r),start=r.ReadInt32(),end=r.ReadInt32()});
        }
        Need(model.hazardCount==n&&!model.overflow,"incomplete risks");
        return model;
    }
    static void Pose(BinaryWriter w,P.Path p){
        w.Write(p.first);w.Write(p.leave);w.Write(p.land);w.Write(p.deck);
        w.Write(p.roof);w.Write(p.wall);w.Write(p.exposed);w.Write(p.warnings);w.Write(p.x);w.Write(p.y);
    }
    static int Run(BinaryReader r,BinaryWriter w){
        Need(Encoding.ASCII.GetString(r.ReadBytes(8))=="SGLIVE01","format");
        int length=r.ReadInt32();
        Need(length>=44&&length<=RouteCheckpoint.MaxFile,"file limit");
        ReplayRoute.Receipt doc;
        using(var m=new MemoryStream(r.ReadBytes(length),false))doc=ReplayRoute.Load(m,2);
        Need(doc.skipped==0&&doc.attempts==doc.rows.Count&&r.ReadInt32()==doc.attempts,"complete receipt");
        w.Write(Encoding.ASCII.GetBytes("SGLIVE02"));w.Write(doc.attempts);
        foreach(var row in doc.rows){
            int tick=r.ReadInt32(),room=r.ReadInt32(),version=r.ReadInt32(),goal=r.ReadInt32(),from=r.ReadInt32();
            int next=r.ReadInt32(),op=r.ReadInt32(),age=r.ReadInt32(),key=r.ReadInt32(),held=r.ReadInt32();
            int flags=r.ReadInt32(),delay=r.ReadInt32(),second=r.ReadInt32(),dash=r.ReadInt32(),n=r.ReadInt32();
            float land=F(r),gx=F(r);
            Need(tick==row.tick&&room==row.room&&version==row.version&&row.goal==goal&&row.start==from&&
                 row.gx==gx&&age>=1&&age<=MovementReceipt.Lifetime&&flags>=0&&flags<8,"source");
            var scene=row.preserved.ForRelease;
            Need(next>=0&&next<scene.decks.Length&&(op==1||op==2)&&key>=0&&(key&~11)==0&&
                held>=0&&held<=262143&&(held&16)==0,"current action");
            var old=new C.Move{edge=new C.Link(from,next,op,0,0,0,0),valid=true,
                aim=land,delay=delay,second=second,boost=dash};
            var forecast=Risks(r,n);
            var result=P.Evaluate(scene,row.before,row.motion,old,age,row.actual,forecast,key,held,(flags&1)>0,(flags&2)>0,(flags&4)>0);
            var p=row.actual;var m=p.first;
            w.Write(tick);w.Write(p.depth);w.Write(m.valid?m.edge.target:-1);w.Write(m.valid?m.edge.op:-1);
            w.Write(p.complete);w.Write(m.valid);w.Write(m.departure);w.Write(result.key);w.Write(result.reason);
            Pose(w,result.kept);Pose(w,result.updated);
        }
        Need(r.BaseStream.Position==r.BaseStream.Length,"input suffix");
        w.Write(-1);return doc.attempts;
    }
    static void Tests(){
        var scene=new W(new[]{new W.Deck(-8,8,3,true),new W.Deck(-8,8,0,false)},new float[0],new float[0]);
        var body=new W.Body{x=0,y=3,width=.25f,height=1,facing=1,airLeft=1,canDash=true,floor=0,ignore=-1};
        var d=MotionFeedback.Dynamics.Default;
        var old=new C.Move{valid=true,edge=new C.Link(0,1,2,0,0,0,0),boost=-1,second=-1};
        var plan=new C.Plan{first=old,depth=1,complete=true};
        var risk=new H();
        var normal=P.Evaluate(scene,body,d,old,8,plan,risk,0,0,false,false,false);
        Need(normal.reason=="review"&&normal.key==24&&normal.updated.deck==1&&normal.kept.deck==-1,"drop");
        Need(P.Evaluate(scene,body,d,old,8,plan,null,0,0,false,false,false).reason=="unknown_risk","unobserved");
        risk.Add(new H.Exposure{x=0,y=2,w=4,h=4,amount=5,start=1,end=8});
        Need(P.Evaluate(scene,body,d,old,8,plan,risk,0,0,false,false,false).reason=="visible_risk","visible exposure");
        risk.Clear();
        Need(P.Evaluate(scene,body,d,old,8,plan,risk,0,16,false,false,false).reason=="unavailable","held");
        Need(P.Evaluate(scene,body,d,old,8,plan,risk,0,0,false,true,false).reason=="boundary","wall");
        plan.first.departure=1;
        Need(P.Evaluate(scene,body,d,old,8,plan,risk,0,0,false,false,false).reason=="approach","new departure");
        plan.first.departure=0;plan.complete=false;
        Need(P.Evaluate(scene,body,d,old,8,plan,risk,0,0,false,false,false).reason=="partial","partial path");
        plan.first.valid=false;
        Need(P.Evaluate(scene,body,d,old,8,plan,risk,0,0,false,false,false).reason=="no_route","missing path");
        Console.WriteLine("PASS "+tests+" checks");
    }
    public static int Main(string[] args){
        try{
            if(args.Length==0){Tests();return 0;}
            Need(args.Length==2,"files");
            using(var f=new BinaryReader(File.OpenRead(args[0])))
            using(var w=new BinaryWriter(new FileStream(args[1],FileMode.CreateNew,FileAccess.Write)))
                Console.WriteLine("PASS original and hazards "+Run(f,w));
            return 0;
        }catch(Exception ex){Console.Error.WriteLine(ex.Message);return 1;}
    }
}
