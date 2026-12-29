using System;
using System.IO;
using System.Text;
using System.Globalization;
using SkulGym;
using Agent=SkulGym.JointHorizon;

// Never loads a game binary. The producing runtime must independently match
// the original stored proposal first. These changes exist in this tool only.
internal static class CompareContact {
    static void Need(bool ok,string why){if(!ok)throw new InvalidDataException(why);}
    static string Float(float v){return v.ToString("R",CultureInfo.InvariantCulture);}
    static string Candidate(string name){
        return "\t"+name+"Actor\t"+name+"Path\t"+name+"Mask\t"+name+"Risk\t"+name+"Loss\t"+name+"Cost\t"+name+"Open\t"+name+"First\t"+name+"Unpriced";
    }
    static Agent.Outcome Winner(Agent.Result result){
        return result.selected==result.baseIndex?result.stay:result.best;
    }
    static string Row(Agent a,Agent.Result q){
        Need(q.valid,"counterfactual validation");
        var o=Winner(q);Need(o.actor==q.selected,"winner");
        return "\t"+String.Join("\t",a.targets[o.actor].id,o.path,a.choices[o.path].Keys(0),Float(o.risk),Float(o.loss),Float(o.score),o.window,o.first,o.unpriced?1:0);
    }
    static Agent.Result Alternative(Agent a,MotionWorld w,Agent.Context s,int chosen,bool permit){
        // The original estimator is landed/(trials+1). Use the same code and
        // the same inputs to apply just the predeclared price transformation.
        if(permit||s.landed>0){s.landed++;s.trials++;}
        return a.Propose(s,w,chosen);
    }
    static void Same(Agent.Result q,Agent.Result reference){
        Need(q.Equals(reference),"unexpected change outside subgroup");
    }
    struct Path {
        internal float risk,x,y;
        internal int deck,blocked;
        internal void Match(Agent.Outcome o){
            Need(o.floor==deck&&o.clipped==blocked&&o.finishX==x&&o.finishY==y&&o.risk==risk,"kinematic parity");
        }
    }
    static Path[] Tracks(Agent a,MotionWorld w,Agent.Context s,int tick,TextWriter trails,out int feasible,out int priced,out int shield){
        var all=new Path[a.choices.Length];bool[] touched=new bool[a.hazardCount];
        feasible=priced=shield=0;
        for(int option=0;option<a.choices.Length;option++){
            var seq=a.choices[option];
            if(!seq.Possible(s,w))continue;
            feasible++;var b=s.body;
            int until=s.protectedSteps,blocked=0;
            float damage=0;
            Array.Clear(touched,0,touched.Length);
            for(int j=1;j<=Agent.Horizon;j++){
                int key=seq.Keys(j-1);
                if((key&32)!=0&&(b.facing!=seq.dir||!b.canDash))key&=~32;
                w.Step(ref b,s.dynamics,key);
                if(b.boosted)until=Math.Max(until,j+s.dashSafety-1);
                if(b.ceiling||b.wall||w.Exposed(b)||(b.floor>=0&&w.decks[b.floor].harm))blocked++;
                if(j>until)for(int h=0;h<a.hazardCount;h++){
                    if(touched[h]||!a.hazards[h].Contains(b,j))continue;
                    touched[h]=true;damage+=a.hazards[h].amount;
                }
                if(trails!=null)trails.WriteLine(String.Join("\t",tick,option,j,key,Float(b.x),Float(b.y),b.floor,Float(damage),
                    b.wall?1:0,b.ceiling?1:0,until>=j?1:0));
            }
            all[option]=new Path{x=b.x,y=b.y,deck=b.floor,risk=damage,blocked=blocked};
            if(damage>s.shield)priced++;
            else if(damage>0)shield++;
        }
        return all;
    }
    static void Verify(Path[] poses,Agent.Result q){
        poses[q.best.path].Match(q.best);poses[q.stay.path].Match(q.stay);
        poses[q.defense.path].Match(q.defense);poses[q.attack.path].Match(q.attack);
    }
    static int Analyze(Stream file,TextWriter result,TextWriter paths,int[] requested){
        var a=new Agent();MotionWorld w=null;int worlds=0,n=0,last=-1,room=0,version=0;
        result.WriteLine("tick\troom\tversion\tform\tprior\tincumbent\tvalid\ttrials\tlanded\thazards\tshield\toptions\tcharged\tabsorbed\tp0\tp1\tp2"+
            Candidate("recorded")+Candidate("bounded")+Candidate("open"));
        paths.WriteLine("tick\tpath\tage\tkey\tx\ty\tfloor\trisk\twall\tceiling\tprotected");
        using(var r=new BinaryReader(file)){
            Need(Encoding.ASCII.GetString(r.ReadBytes(8))=="SGJOIN01"&&r.ReadInt32()==Agent.Horizon&&r.ReadInt64()>0,"wire");
            for(;;){
                int tag=r.ReadByte();
                if(tag==0){
                    Need(r.ReadInt32()==worlds&&r.ReadInt32()==n&&r.ReadInt32()==last&&file.Position==file.Length,"closure");
                    return n;
                }
                if(tag==1){
                    room=r.ReadInt32();version=r.ReadInt32();
                    w=CheckJointTape.ReadWorld(r);worlds++;continue;
                }
                Need(tag==2&&w!=null,"order");
                int t=r.ReadInt32();
                Need(t>last&&r.ReadInt32()==room&&r.ReadInt32()==version,"stale input");
                last=t;n++;
                string form=r.ReadString();int previous=r.ReadInt32(),chosen=r.ReadInt32();
                var s=CheckJointTape.Context(r,a);
                Need(r.ReadInt64()>=0&&chosen>=0&&chosen<a.targetCount,"control");
                Agent.Result original=a.Propose(s,w,chosen);
                CheckJointTape.Verify(r,original);
                result.Write(String.Join("\t",t,room,version,form,previous,a.targets[chosen].id,original.valid?1:0,s.trials,s.landed,a.hazardCount,Float(s.shield)));
                if(!original.valid){result.WriteLine(new string('\t',33));continue;}
                var corrected=Alternative(a,w,s,chosen,false);
                var open=Alternative(a,w,s,chosen,true);
                if(s.landed==0)Same(corrected,original);else Same(corrected,open);
                int count,priced,shield;
                var trajectories=Tracks(a,w,s,t,Array.BinarySearch(requested,t)>=0?paths:null,out count,out priced,out shield);
                Verify(trajectories,original);Verify(trajectories,corrected);Verify(trajectories,open);
                float p0=Agent.Conversion(s.trials,s.landed),p2=Agent.Conversion(s.trials+1,s.landed+1),p1=s.landed==0?0:p2;
                result.Write("\t"+String.Join("\t",count,priced,shield,Float(p0),Float(p1),Float(p2)));
                result.WriteLine(Row(a,original)+Row(a,corrected)+Row(a,open));
            }
        }
    }
    static void Examples(){
        var s=new Agent.Context{body=new MotionWorld.Body{x=0,y=0,height=1,width=.25f,floor=0,facing=1,airLeft=1,canDash=true,ignore=-1},
            dynamics=MotionFeedback.Dynamics.Default,health=90,canJump=true,dashSafety=13,reach=1.16f};
        var a=new Agent();
        a.Add(new Agent.Candidate{id=1,slot=1,deck=0,x=.7f,y=0,half=.5f,height=1,gapX=.2f,prior=.2f});
        a.Add(new Agent.Exposure{x=0,y=.5f,w=.4f,h=.55f,amount=9,start=8,end=12});
        var w=new MotionWorld(new[]{new MotionWorld.Deck(-30,30,0)},null,null);
        var baseline=a.Propose(s,w,0);var bounded=Alternative(a,w,s,0,false);var open=Alternative(a,w,s,0,true);
        Same(baseline,bounded);
        Need(Winner(bounded).loss==0&&Winner(open).loss>0,"unjustified trade control");
        s.trials=2;s.landed=1;
        baseline=a.Propose(s,w,0);bounded=Alternative(a,w,s,0,false);open=Alternative(a,w,s,0,true);
        Same(bounded,open);
        Need(Winner(baseline).loss==0&&Winner(bounded).loss>0,"evidence pricing");
        s.health=1;
        Need(!Winner(Alternative(a,w,s,0,true)).lethal,"health bound");
        int f,c,h;
        var tracks=Tracks(a,w,s,0,null,out f,out c,out h);
        Need(c>0&&f>c&&h==0,"path exposure");
        Verify(tracks,a.Propose(s,w,0));
        s.shield=9;
        Tracks(a,w,s,0,null,out f,out c,out h);
        Need(c==0&&h>0,"absorbed");
        Console.WriteLine("PASS protective and permissive conditions, lethal guard and route replay");
    }
    static int Main(string[] args){
        try{
            if(args.Length==0){Examples();return 0;}
            if(args.Length!=4)throw new ArgumentException("input, comparisons, traces, tick list");
            var ticks=Array.ConvertAll(File.ReadAllLines(args[3]),Int32.Parse);
            Array.Sort(ticks);
            Need(ticks.Length<=32,"keep only requested case traces");
            int count;
            using(var file=File.OpenRead(args[0]))
            using(var scores=new StreamWriter(new FileStream(args[1],FileMode.CreateNew),new UTF8Encoding(false)))
            using(var paths=new StreamWriter(new FileStream(args[2],FileMode.CreateNew),new UTF8Encoding(false))){
                count=Analyze(file,scores,paths,ticks);
            }
            Console.WriteLine("PASS counterfactual replay "+count);
            return 0;
        }catch(Exception e){Console.Error.WriteLine(e.Message);return 1;}
    }
}
