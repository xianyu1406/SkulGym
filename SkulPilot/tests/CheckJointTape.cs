using System;
using System.IO;
using System.Text;
using System.Globalization;
using System.Collections.Generic;
using SkulGym;
using Agent=SkulGym.JointHorizon;
using Body=SkulGym.MotionWorld.Body;
using Deck=SkulGym.MotionWorld.Deck;
using D=SkulGym.MotionFeedback.Dynamics;

// Decode the recorder independently and compare *all* stored result bits
// before using a snapshot for a same-input sensitivity analysis.
internal sealed class CheckJointTape {
    static void Need(bool ok,string message){if(!ok)throw new InvalidDataException(message);}
    static string F(double a){return a.ToString("R",CultureInfo.InvariantCulture);}
    static float[] Vector(BinaryReader r){
        int n=r.ReadInt32();Need(n>=0&&n%4==0&&n<=400000,"geometry size");
        float[] v=new float[n];
        for(int i=0;i<n;i++){v[i]=r.ReadSingle();Need(!Single.IsNaN(v[i])&&!Single.IsInfinity(v[i]),"geometry");}
        return v;
    }
    internal static MotionWorld ReadWorld(BinaryReader r){
        int n=r.ReadInt32();Need(n>=0&&n<40000,"surface count");var deck=new Deck[n];
        for(int i=0;i<n;i++){
            deck[i]=new Deck(r.ReadSingle(),r.ReadSingle(),r.ReadSingle(),r.ReadBoolean(),r.ReadBoolean(),r.ReadBoolean());
            Need(deck[i].l<=deck[i].r&&Math.Abs(deck[i].y)<1000000,"surface");
        }
        return new MotionWorld(deck,Vector(r),Vector(r));
    }
    internal static Agent.Context Context(BinaryReader r,Agent model){
        var b=new Body{x=r.ReadSingle(),y=r.ReadSingle(),vy=r.ReadSingle(),width=r.ReadSingle(),height=r.ReadSingle(),
            facing=r.ReadInt32(),floor=r.ReadInt32(),airLeft=r.ReadInt32(),dashLeft=r.ReadInt32(),dashSide=r.ReadInt32(),
            canDash=r.ReadBoolean(),wall=r.ReadBoolean(),ceiling=r.ReadBoolean(),launched=r.ReadBoolean(),
            dropped=r.ReadBoolean(),boosted=r.ReadBoolean(),ignore=r.ReadInt32(),extraAt=r.ReadInt32()};
        var d=new D{walk=r.ReadSingle(),air=r.ReadSingle(),launch=r.ReadSingle(),g=r.ReadSingle(),drop=r.ReadSingle(),reach=r.ReadSingle(),
            duration=r.ReadInt32(),observedDash=r.ReadInt32(),strides=r.ReadInt32(),leaps=r.ReadInt32()};
        var scene=new Agent.Context{body=b,dynamics=d,health=r.ReadSingle(),shield=r.ReadSingle(),reach=r.ReadSingle(),
            protectedSteps=r.ReadInt32(),dashSafety=r.ReadInt32(),attackDelay=r.ReadInt32(),trials=r.ReadInt32(),landed=r.ReadInt32(),
            canJump=r.ReadBoolean()};
        int units=r.ReadInt32(),risks=r.ReadInt32();model.Clear();model.overflow=r.ReadBoolean();
        Need(units>0&&units<=Agent.MaxTargets&&risks>=0&&risks<=Agent.MaxDanger,"bounds");
        for(int i=0;i<units;i++){
            var c=new Agent.Candidate{id=r.ReadInt32(),slot=r.ReadInt32(),deck=r.ReadInt32(),x=r.ReadSingle(),y=r.ReadSingle(),
                vx=r.ReadSingle(),vy=r.ReadSingle(),half=r.ReadSingle(),height=r.ReadSingle(),gapX=r.ReadSingle(),gapY=r.ReadSingle(),
                prior=r.ReadSingle(),hidden=r.ReadBoolean()};
            model.Add(c);
        }
        for(int i=0;i<risks;i++){
            var x=new Agent.Exposure{x=r.ReadSingle(),y=r.ReadSingle(),vx=r.ReadSingle(),vy=r.ReadSingle(),
                w=r.ReadSingle(),h=r.ReadSingle(),amount=r.ReadSingle(),ux=r.ReadSingle(),uy=r.ReadSingle(),rx=r.ReadSingle(),ry=r.ReadSingle(),
                start=r.ReadInt32(),end=r.ReadInt32()};
            model.Add(x);
        }
        return scene;
    }
    internal static void Verify(BinaryReader r,Agent.Result res){
        using(var m=new MemoryStream()){
            using(var w=new BinaryWriter(m)){
                JointTape.Result(w,res);w.Flush();
                var expect=m.ToArray();var recorded=r.ReadBytes(expect.Length);
                Need(recorded.Length==expect.Length,"result length");
                for(int j=0;j<expect.Length;j++)Need(recorded[j]==expect[j],"score parity");
            }
        }
    }
    static string Fields(string prefix){
        string s="";
        foreach(string col in new[]{"Id","Path","Mask","First","Window","Floor","Clipped","Risk","Loss","Left","Effort","X","Y","Cost","AttackOnly","Lethal","Unpriced"})s+="\t"+prefix+col;
        return s;
    }
    static string Values(Agent x,Agent.Outcome o){
        return "\t"+String.Join("\t",x.targets[o.actor].id,o.path,x.choices[o.path].Keys(0),o.first,o.window,o.floor,o.clipped,
            F(o.risk),F(o.loss),F(o.remaining),F(o.progress),F(o.finishX),F(o.finishY),F(o.score),F(o.attackOnly),o.lethal?1:0,o.unpriced?1:0);
    }
    static int Id(Agent a,Agent.Result r){return r.valid?a.targets[r.selected].id:0;}
    static string Change(Agent a,Agent.Result r){
        if(!r.valid)return "\t0\t-1\t0";
        var o=r.selected==r.baseIndex?r.stay:r.best;
        return "\t"+Id(a,r)+"\t"+o.path+"\t"+a.choices[o.path].Keys(0);
    }
    static string No(string name){return "\t"+name+"Id\t"+name+"Path\t"+name+"Mask";}
    static void Ablate(TextWriter output,Agent a,Agent.Context s,MotionWorld world,int chosen){
        var copy=s;copy.trials=copy.landed=0;
        output.Write(Change(a,a.Propose(copy,world,chosen)));
        copy=s;copy.dynamics=D.Default;
        output.Write(Change(a,a.Propose(copy,world,chosen)));
        int live=a.hazardCount;a.hazardCount=0;
        output.Write(Change(a,a.Propose(s,world,chosen)));a.hazardCount=live;
        var save=new Agent.Candidate[a.targetCount];
        Array.Copy(a.targets,save,save.Length);
        for(int i=0;i<a.targetCount;i++)a.targets[i].vx=a.targets[i].vy=0;
        output.Write(Change(a,a.Propose(s,world,chosen)));
        Array.Copy(save,a.targets,save.Length);
        for(int i=0;i<a.targetCount;i++)a.targets[i].prior=a.targets[i].gapX+2.35f*a.targets[i].gapY;
        output.Write(Change(a,a.Propose(s,world,chosen)));
        Array.Copy(save,a.targets,save.Length);
    }
    static int Run(Stream source,TextWriter output,TextWriter units,bool ablations){
        var labels=Fields("joint")+Fields("inc")+Fields("attack")+Fields("safe");
        if(ablations)labels+=No("noHistory")+No("defaultMotor")+No("noHazards")+No("frozenTargets")+No("noPrior");
        output.WriteLine("tick\troom\tversion\tform\tprior\tx\ty\tfloor\thp\tshield\treach\ttrials\tlanded\tchoices\tdanger\tchosen\tvalid\tstable\tnominal\tslow\tfast\tselected\tcalls\tsolve_us"+labels);
        units.WriteLine("tick\troom\tid\tslot\tdeck\tx\ty\tvx\tvy\thalf\theight\tgapX\tgapY\tvalue\thidden");
        var a=new Agent();int t=-1,room=-1,version=-1,n=0,worlds=0;MotionWorld world=null;
        using(var r=new BinaryReader(source)){
            Need(Encoding.ASCII.GetString(r.ReadBytes(8))=="SGJOIN01"&&r.ReadInt32()==Agent.Horizon,"magic and horizon");
            long hz=r.ReadInt64();Need(hz>0,"clock");
            for(;;){
                int k=r.ReadByte();
                if(k==0){
                    Need(r.ReadInt32()==worlds&&r.ReadInt32()==n&&r.ReadInt32()==t&&source.Position==source.Length,"closure");
                    return n;
                }
                if(k==1){
                    room=r.ReadInt32();version=r.ReadInt32();world=ReadWorld(r);worlds++;continue;
                }
                Need(k==2&&world!=null,"record");
                int tick=r.ReadInt32();
                Need(tick>t&&room==r.ReadInt32()&&version==r.ReadInt32(),"order or stale world");
                t=tick;string form=r.ReadString();Need(form.Length>0&&form.IndexOfAny(new[]{'\t','\r','\n'})<0,"form");
                int previous=r.ReadInt32(),chosen=r.ReadInt32();
                var s=Context(r,a);
                long elapsed=r.ReadInt64();
                Need(chosen>=0&&chosen<a.targetCount&&elapsed>=0,"selected");
                var q=a.Propose(s,world,chosen);
                Verify(r,q);
                output.Write(String.Join("\t",tick,room,version,form,previous,F(s.body.x),F(s.body.y),s.body.floor,F(s.health),F(s.shield),
                    F(s.reach),s.trials,s.landed,a.targetCount,a.hazardCount,a.targets[chosen].id,q.valid?1:0,q.unanimous?1:0,
                    a.targets[q.nominal].id,a.targets[q.slow].id,a.targets[q.fast].id,Id(a,q),q.calls,F(elapsed*1e6/hz)));
                if(q.valid){
                    output.Write(Values(a,q.best));output.Write(Values(a,q.stay));output.Write(Values(a,q.attack));output.Write(Values(a,q.defense));
                    if(ablations)Ablate(output,a,s,world,chosen);
                }else foreach(char c in labels)if(c=='\t')output.Write('\t');
                output.WriteLine();
                for(int i=0;i<a.targetCount;i++){
                    var e=a.targets[i];
                    units.WriteLine(String.Join("\t",tick,room,e.id,e.slot,e.deck,F(e.x),F(e.y),F(e.vx),F(e.vy),F(e.half),F(e.height),
                            F(e.gapX),F(e.gapY),F(e.prior),e.hidden?1:0));
                }
                n++;
            }
        }
    }
    static byte[] Example(bool empty){
        using(var buffer=new MemoryStream()){
            using(var outbox=new JointTape(buffer)){
                if(!empty){
                    var x=new Agent();var d=D.Default;var b=new Body{x=.25f,y=0,vy=-.01f,height=1,width=.26f,floor=0,facing=1,airLeft=1,canDash=true,ignore=-1};
                    var s=new Agent.Context{body=b,dynamics=d,health=90,reach=1.23f,dashSafety=12,canJump=true};
                    var seg=new[]{-1f,5f,3.4f,3.6f};
                    var zone=new[]{-8f,0f,-7.2f,.31f};
                    var w=new MotionWorld(new[]{new Deck(-20,20,0),new Deck(4,7,2,true)},seg,zone);
                    x.Add(new Agent.Candidate{id=20,slot=6,x=3,y=0,half=.55f,height=.84f,prior=4,deck=0});
                    x.Add(new Agent.Candidate{id=-109,slot=2,x=2,y=0,vx=-.03f,half=.45f,height=1,prior=2,deck=0});
                    x.Add(new Agent.Exposure{x=1.4f,y=.5f,w=.5f,h=.7f,start=11,end=17,amount=8});
                    for(int i=0;i<12;i++){
                        int v=1+i/6;
                        if(i%6==0)outbox.Scene(11,v,w,seg,zone);
                        s.trials=i;s.landed=i/2;s.body.x+=.15f;
                        var proposal=x.Propose(s,w,i%2);
                        Need(proposal.valid,"example");
                        outbox.Decision(i*6,11,v,"Form_1",2,i%2,s,x,proposal,1+i);
                    }
                }
            }
            return buffer.ToArray();
        }
    }
    static void Reject(byte[] input){
        try{Run(new MemoryStream(input),TextWriter.Null,TextWriter.Null,false);}
        catch(InvalidDataException){return;}
        catch(EndOfStreamException){return;}
        throw new InvalidOperationException("accepted altered trace");
    }
    static void Check(){
        var x=Example(false);var s=new StringWriter();var units=new StringWriter();
        Need(Run(new MemoryStream(x),s,units,true)==12,"samples");
        var lines=s.ToString().TrimEnd().Split('\n');Need(lines.Length==13,"length");
        foreach(var row in lines)Need(row.Split('\t').Length==lines[0].Split('\t').Length,"width");
        Need(units.ToString().TrimEnd().Split('\n').Length==25,"opponents");
        Need(Run(new MemoryStream(Example(true)),TextWriter.Null,TextWriter.Null,false)==0,"no opportunity");
        for(int j=0;j<4;j++){
            var other=(byte[])x.Clone();int k=j==0?0:j==1?x.Length-1:j==2?x.Length-14:x.Length-27;
            other[k]^=1;Reject(other);
        }
        Array.Resize(ref x,x.Length+1);Reject(x);
        Array.Resize(ref x,x.Length-7);Reject(x);
        Console.WriteLine("PASS joint scene replay, 12 decisions, five recomputations, empty and six negative cases");
    }
    static int Main(string[] args){
        try{
            if(args.Length==0){Check();return 0;}
            if(args.Length!=3)throw new ArgumentException("input, output and target table");
            int n;
            using(var f=File.OpenRead(args[0]))
            using(var t=new StreamWriter(new FileStream(args[1],FileMode.CreateNew),new UTF8Encoding(false)))
            using(var u=new StreamWriter(new FileStream(args[2],FileMode.CreateNew),new UTF8Encoding(false))){
                n=Run(f,t,u,true);
            }
            Console.WriteLine("PASS deterministic joint replay "+n);
            return 0;
        }catch(Exception e){Console.Error.WriteLine(e.Message);return 1;}
    }
}
