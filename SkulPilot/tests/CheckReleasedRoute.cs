// Offline physical feasibility at a request's release. The simulator sees only
// frames that were observable before the evaluated control. No game actions.
using System;
using System.IO;
using System.Text;
using System.Collections.Generic;
using SkulGym;
using B=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;
using C=SkulGym.ContactPlanner;
using W=SkulGym.MotionWorld;

internal static class CheckReleasedRoute {
    sealed class Scene {
        internal int room,version,tick;
        internal W world;
        internal C.Link[][] links;
    }
    sealed class State {
        internal MotorFrame pose;
        internal int sent;
        internal D movement;
        internal Scene scene;
    }
    static void Need(bool x,string why){if(!x)throw new InvalidDataException(why);}
    static int Count(BinaryReader f,int limit){
        int n=f.ReadInt32();
        Need(n>=0&&n<=limit,"invalid length");return n;
    }
    static float F(BinaryReader r){
        float a=r.ReadSingle();Need(!float.IsNaN(a)&&!float.IsInfinity(a),"number");return a;
    }
    static float[] Lines(BinaryReader f){
        float[] lines=new float[4*Count(f,25000)];
        for(int i=0;i<lines.Length;i++)lines[i]=F(f);return lines;
    }
    static Scene Terrain(BinaryReader f){
        var a=new Scene{room=f.ReadInt32(),version=f.ReadInt32(),tick=f.ReadInt32()};
        W.Deck[] floors=new W.Deck[Count(f,30000)];Need(floors.Length>0,"no supports");
        for(int i=0;i<floors.Length;i++){
            float left=F(f),right=F(f),y=F(f);
            int flags=Count(f,7);Need(left<=right,"support order");
            floors[i]=new W.Deck(left,right,y,(flags&1)!=0,(flags&2)!=0,(flags&4)!=0);
        }
        a.world=new W(floors,Lines(f),Lines(f));return a;
    }
    static void Graph(BinaryReader f,Scene a){
        W.Deck[] decks=a.world.decks;
        var table=new List<C.Link>[decks.Length];int n=Count(f,300000);
        for(int i=0;i<table.Length;i++)table[i]=new List<C.Link>();
        for(int i=0;i<n;i++){
            int from=Count(f,table.Length-1),to=Count(f,table.Length-1),op=Count(f,20);
            float x=F(f),y=F(f),seconds=F(f),penalty=F(f);
            float ideal=Math.Abs(x-y)*.13f+(op==1?(decks[to].y-decks[from].y>2.27f?.91f:.59f):.32f)+.035f*Math.Max(0,decks[from].y-decks[to].y);
            // Only the setup price and streamed penalty are known in the
            // unbound graph. Do not fill later response history from a replay.
            float price=Math.Max(0,seconds-ideal)+penalty;
            if(decks[to].harm)price+=15;
            table[from].Add(new C.Link(from,to,op,x,y,60*Math.Max(0,price),table[from].Count));
        }
        a.links=Array.ConvertAll(table,v=>v.ToArray());
    }
    static State Pose(BinaryReader r,Scene[] scenes,int t){
        int tick=r.ReadInt32(),room=r.ReadInt32(),scene=r.ReadInt32(),player=r.ReadInt32();
        int sent=Count(r,262143),held=Count(r,262143),floor=r.ReadInt32(),facing=r.ReadInt32();
        int used=r.ReadInt32(),available=r.ReadInt32(),flags=Count(r,63);
        var p=new MotorFrame{tick=t,room=room,form=player==0?null:player.ToString(System.Globalization.CultureInfo.InvariantCulture),
            held=held,surface=floor,heading=facing,air=used,ground=(flags&1)>0,valid=(flags&2)>0,wall=(flags&4)>0,
            ceiling=(flags&8)>0,dashing=(flags&16)>0,ready=(flags&32)>0,
            x=F(r),y=F(r),vx=F(r)/60f,vy=F(r)/60f,width=F(r),height=F(r)};
        Need(tick==t&&scene>=-1&&scene<scenes.Length&&available>=-1,"pose");
        var layout=scene<0?null:scenes[scene];
        Need(layout==null||layout.room==room&&layout.tick<=t&&floor<layout.world.decks.Length,"layout");
        return new State{pose=p,sent=sent,scene=layout};
    }
    static void Dynamics(BinaryWriter w,D d){
        w.Write(d.walk);w.Write(d.air);w.Write(d.launch);w.Write(d.g);w.Write(d.drop);w.Write(d.reach);
        w.Write(d.duration);w.Write(d.observedDash);w.Write(d.strides);w.Write(d.leaps);
    }
    static void Travel(BinaryWriter w,State now,C.Move m,int age){
        var b=W.From(now.pose);var world=now.scene.world;
        int start=b.floor,arrival=-1,site=-1,initial=0,ceiling=0,side=0,hazard=0,first=-1;
        bool went=false;
        for(int j=0;j<120;j++){
            int key=C.Keys(b,m,age+j,now.movement);
            if(j==0)initial=key;
            world.Step(ref b,now.movement,key);
            if(b.ceiling)ceiling++;if(b.wall)side++;if(world.Exposed(b))hazard++;
            if(b.floor<0||b.floor!=start){
                went=true;
                if(first==-1)first=j+1;
            }
            if(went&&b.floor>=0){arrival=j+1;site=b.floor;break;}
        }
        w.Write(initial);w.Write(first);w.Write(arrival);w.Write(site);
        w.Write(ceiling);w.Write(side);w.Write(hazard);w.Write(b.x);w.Write(b.y);
    }
    static void Report(BinaryWriter w,C planner,State current,int goal,float gx,int left,int right){
        var b=W.From(current.pose);var d=current.movement;
        var plan=planner.Solve(b,goal,gx,d);
        var pick=plan.first;
        int mask=-1,kind=0;
        if(pick.valid){
            float dx=pick.departure-b.x;
            if(Math.Abs(dx)>Math.Max(.06f,d.walk*.66f)){
                bool trapped=dx>0?right!=0:left!=0;
                if(trapped){kind=3;mask=-1;}else{kind=1;mask=dx<0?1:2;}
            }else{
                mask=C.Keys(b,pick,0,d);kind=2;
            }
        }
        w.Write(pick.valid);w.Write(plan.complete);w.Write(plan.boundary);w.Write(planner.Limited);
        w.Write(kind);w.Write(mask);w.Write(pick.valid?pick.edge.target:-1);w.Write(pick.valid?pick.edge.op:-1);
        w.Write(plan.depth);w.Write(pick.frames);w.Write(planner.steps);
        w.Write(pick.departure);w.Write(pick.aim);w.Write(pick.arrival);
        if(pick.valid)Travel(w,current,pick,0);
    }
    static bool Same(W a,C p){
        using(var x=new MemoryStream())using(var left=new BinaryWriter(x))
        using(var y=new MemoryStream())using(var right=new BinaryWriter(y)){
            a.WriteWorld(left);
            p.WriteState(right);
            left.Flush();right.Flush();
            var u=x.ToArray();var v=y.ToArray();
            if(u.Length>v.Length)return false;
            for(int i=0;i<u.Length;i++)if(u[i]!=v[i])return false;
            return true;
        }
    }
    static int Run(BinaryReader r,BinaryWriter w){
        Need(Encoding.ASCII.GetString(r.ReadBytes(8))=="SGREL001","header");
        int n=Count(r,1000000),rooms=Count(r,5000);
        var graphs=new Scene[rooms];
        for(int i=0;i<rooms;i++)graphs[i]=Terrain(r);
        w.Write(Encoding.ASCII.GetBytes("SGREL002"));w.Write(n);
        var states=new State[n];
        var motor=new MotionFeedback();motor.Reset();
        for(int i=0;i<n;i++){
            State record=Pose(r,graphs,i);
            motor.Observe(record.pose,i==0?0:states[i-1].sent);
            record.movement=motor.Estimate();states[i]=record;
            Dynamics(w,record.movement);
        }
        foreach(var a in graphs)Graph(r,a);
        int length=Count(r,RouteCheckpoint.MaxFile);
        var lookup=new Dictionary<int,ReplayRoute.Result>();
        if(length>0){
            using(var file=new MemoryStream(r.ReadBytes(length),false)){
                var plans=ReplayRoute.Load(file,2);
                Need(plans.attempts==plans.rows.Count&&plans.skipped==0,"omitted inputs");
                foreach(var entry in plans.rows)lookup.Add(entry.tick,entry);
            }
        }
        int size=Count(r,n),previous=-1;
        w.Write(size);w.Write(lookup.Count);
        for(int i=0;i<size;i++){
            int begin=Count(r,n-1),t=Count(r,n-1),source=Count(r,99),dest=Count(r,99);
            int goal=Count(r,99),op=Count(r,2),age=Count(r,24),left=Count(r,1),right=Count(r,1);
            int delay=r.ReadInt32(),second=r.ReadInt32(),dash=r.ReadInt32();
            float launch=F(r),aim=F(r),gx=F(r);
            Need(t>previous&&t>begin&&age==t-begin&&op>=1,"release interval");
            previous=t;
            State original=states[begin],now=states[t];
            var a=now.scene;
            Need(a!=null&&original.scene==a&&original.pose.surface==source&&now.pose.surface==source&&
                 now.pose.ground&&now.pose.valid&&!now.pose.dashing&&(now.pose.held&16)==0,"source support");
            Need(a.links.Length<=100&&goal<a.links.Length&&source<a.links.Length&&dest<a.links.Length,"support id");
            int matches=0;
            var m=new C.Move{aim=aim,departure=launch,second=second,boost=dash,delay=delay,valid=true};
            foreach(var e in a.links[source])if(e.target==dest&&e.op==op){m.edge=e;matches++;}
            Need(matches==1,"ambiguous edge");
            w.Write(begin);w.Write(t);w.Write(source);w.Write(dest);w.Write(goal);w.Write(op);
            Travel(w,now,m,age);Travel(w,now,m,0);
            Report(w,new C(a.world,a.links),now,goal,gx,left,right);
            ReplayRoute.Result checkpoint;
            bool found=lookup.TryGetValue(begin,out checkpoint);
            w.Write(found);
            if(found){
                Need(checkpoint.room==a.room&&checkpoint.version==a.version&&checkpoint.start==source&&
                     checkpoint.goal==goal&&checkpoint.actual.first.valid&&checkpoint.actual.first.edge.target==dest&&
                     checkpoint.actual.first.edge.op==op,"origin");
                Need(Same(a.world,checkpoint.preserved),"recorded geometry");
                Need(checkpoint.before.x==original.pose.x&&checkpoint.before.y==original.pose.y&&
                     checkpoint.motion.Equals(original.movement),"movement reconstruction");
                Report(w,checkpoint.preserved,now,goal,gx,left,right);
            }
        }
        w.Write(-1);w.Write(size);
        Need(r.BaseStream.Position==r.BaseStream.Length,"extra input");
        return size;
    }
    public static int Main(string[] args){
        try{
            Need(args.Length==2,"arguments");
            using(var f=new BinaryReader(File.OpenRead(args[0])))
            using(var w=new BinaryWriter(new FileStream(args[1],FileMode.CreateNew,FileAccess.Write)))
                Console.WriteLine("PASS replay "+Run(f,w));
            return 0;
        }catch(Exception ex){Console.Error.WriteLine(ex.Message);return 1;}
    }
}
