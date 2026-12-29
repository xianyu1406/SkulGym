using System;
using System.IO;
using System.Text;
using System.Globalization;
using SkulGym;
using Agent=SkulGym.JointHorizon;
using Arm=SkulGym.PrioritySpan.Policy;

internal static class CompareTactics {
    static void Need(bool ok,string label){if(!ok)throw new InvalidDataException(label);}
    static string F(float x){return x.ToString("R",CultureInfo.InvariantCulture);}
    static string Fields(string label){
        var cols=new[]{"Actor","Mask","Path","Stable","Nominal","First","Window","Risk","Loss","Blocks","IncRisk","IncBlocks","Unpriced","Doom","Hidden","Reason"};
        string all="";
        foreach(var col in cols)all+="\t"+label+col;
        return all;
    }
    static string Explain(Agent a,Agent.Result q){
        if(q.nominal==q.baseIndex)return "current";
        if(!q.unanimous)return "unstable";
        if(q.best.unpriced)return "no_contact";
        if(q.best.risk>q.stay.risk)return "harm";
        if(q.best.clipped>q.stay.clipped)return "blocked";
        if(a.targets[q.nominal].hidden)return "hidden";
        if(q.best.lethal)return "lethal";
        return "suggest";
    }
    static string Describe(Agent a,Agent.Result q){
        var selected=q.baseIndex==q.selected?q.stay:q.best;
        string why=Explain(a,q);
        Need(q.valid&&q.selected==selected.actor&&((q.selected!=q.baseIndex)==(why=="suggest")),"decision audit");
        return "\t"+String.Join("\t",a.targets[q.selected].id,a.choices[selected.path].Keys(0),selected.path,
            q.unanimous?1:0,a.targets[q.nominal].id,selected.first,selected.window,F(selected.risk),F(selected.loss),
            selected.clipped,F(q.stay.risk),q.stay.clipped,q.best.unpriced?1:0,q.best.lethal?1:0,a.targets[q.nominal].hidden?1:0,why);
    }
    static int Run(Stream source,TextWriter output){
        var model=new Agent();var scaling=new PrioritySpan();
        MotionWorld scene=null;
        int worlds=0,room=-1,version=-1,last=-1,n=0;
        output.WriteLine("tick\troom\tform\tactual\tcount\tvalid\tlow\thigh\tspan\tweight\tspeed"+Fields("original")+Fields("limited")+Fields("off"));
        using(var r=new BinaryReader(source)){
            Need(Encoding.ASCII.GetString(r.ReadBytes(8))=="SGJOIN01"&&r.ReadInt32()==Agent.Horizon&&r.ReadInt64()>0,"header");
            for(;;){
                int type=r.ReadByte();
                if(type==0){
                    Need(r.ReadInt32()==worlds&&r.ReadInt32()==n&&r.ReadInt32()==last&&source.Position==source.Length,"closure");
                    return n;
                }
                if(type==1){
                    room=r.ReadInt32();version=r.ReadInt32();scene=CheckJointTape.ReadWorld(r);worlds++;continue;
                }
                Need(type==2&&scene!=null,"state");
                int tick=r.ReadInt32();
                Need(tick>last&&r.ReadInt32()==room&&r.ReadInt32()==version,"order");
                last=tick;n++;
                string form=r.ReadString();r.ReadInt32();int choice=r.ReadInt32();
                var s=CheckJointTape.Context(r,model);
                Need(r.ReadInt64()>=0&&choice>=0&&choice<model.targetCount,"timing");
                var record=scaling.Evaluate(model,scene,s,choice,Arm.Unchanged);
                CheckJointTape.Verify(r,record);
                output.Write(String.Join("\t",tick,room,form,model.targets[choice].id,model.targetCount,record.valid?1:0));
                if(!record.valid){output.WriteLine(new string('\t',53));continue;}
                var shorter=scaling.Evaluate(model,scene,s,choice,Arm.Limited);
                var zero=scaling.Evaluate(model,scene,s,choice,Arm.Removed);
                Need(scaling.weight>0&&scaling.weight<=1&&scaling.weight*scaling.range<=Agent.Horizon+.00001f,"scale");
                Need(record.Equals(model.Propose(s,scene,choice)),"logged inputs were changed");
                output.Write("\t"+String.Join("\t",F(scaling.lowest),F(scaling.largest),F(scaling.range),F(scaling.weight),F(s.dynamics.walk)));
                output.WriteLine(Describe(model,record)+Describe(model,shorter)+Describe(model,zero));
            }
        }
    }
    static void Test(){
        var s=new Agent.Context{body=new MotionWorld.Body{x=0,y=0,width=.25f,height=1,facing=1,airLeft=1,floor=0,ignore=-1,canDash=true},
            dynamics=MotionFeedback.Dynamics.Default,health=90,reach=1.16f,canJump=true,dashSafety=13};
        var w=new MotionWorld(new[]{new MotionWorld.Deck(-20,20,0)},null,null);
        var a=new Agent();var p=new PrioritySpan();
        a.Add(new Agent.Candidate{id=-11,x=8,half=.5f,height=1,gapX=7.5f,prior=-17.5f});
        a.Add(new Agent.Candidate{id=41,x=1,half=.5f,height=1,gapX=.5f,prior=.5f});
        var original=a.Propose(s,w,0);
        var limited=p.Evaluate(a,w,s,0,Arm.Limited);
        Need(original.selected==0&&limited.selected==1,"change from unreachable to reachable");
        Need(p.range>250&&p.range*p.weight<Agent.Horizon,"time bound");
        Need(a.targets[0].prior==-17.5f&&a.targets[1].prior==.5f&&a.Propose(s,w,0).Equals(original),"saved inputs");
        float before=p.weight;
        a.targets[0].prior+=3;a.targets[1].prior+=3;
        var shifted=p.Evaluate(a,w,s,0,Arm.Limited);
        Need(before==p.weight&&shifted.selected==limited.selected&&shifted.best.path==limited.best.path,"common offset");
        a.targets[1].hidden=true;
        Need(p.Evaluate(a,w,s,0,Arm.Limited).selected==0,"hidden actor");
        a.targets[1].hidden=false;
        a.targets[0].prior=10.5f;
        Need(a.Propose(s,w,0).Equals(p.Evaluate(a,w,s,0,Arm.Limited))&&p.range==0&&p.weight==1,"equal offsets");
        var v=a.targets[0];a.targets[0]=a.targets[1];a.targets[1]=v;
        Need(p.Evaluate(a,w,s,1,Arm.Limited).selected==0,"permutation");
        a.Clear();
        bool denied=false;
        try{p.Measure(a,s);}catch(InvalidOperationException){denied=true;}
        Need(denied,"no observations");
        Console.WriteLine("PASS horizon cap, identity, offset, reach, actor bounds, permutation and missing observations");
    }
    static int Main(string[] args){
        try{
            if(args.Length==0){Test();return 0;}
            if(args.Length!=2)throw new ArgumentException("source and output");
            int n;
            using(var tape=File.OpenRead(args[0]))
            using(var t=new StreamWriter(new FileStream(args[1],FileMode.CreateNew),new UTF8Encoding(false))){
                n=Run(tape,t);
            }
            Console.WriteLine("PASS priority replay "+n);
            return 0;
        }catch(Exception e){Console.Error.WriteLine(e.Message);return 1;}
    }
}
