using System;
using System.IO;
using System.Text;
using System.Globalization;
using SkulGym;
using H=SkulGym.JointHorizon;
using D=SkulGym.MotionFeedback.Dynamics;

internal static class CompareJumpAccess {
    static void Need(bool value,string why){if(!value)throw new InvalidDataException(why);}
    static string F(float v){return v.ToString("R",CultureInfo.InvariantCulture);}
    static H.Outcome Final(H.Result q){return q.baseIndex==q.selected?q.stay:q.best;}
    static int[] Count(H a,MotionWorld w,H.Context s){
        int[] n=new int[5];
        foreach(var path in a.choices){
            if(!path.Possible(s,w))continue;
            n[0]++;
            if(path.press==16)n[s.body.floor>=0?1:2]++;
            if(path.press==24)n[3]++;
            if(path.press==32)n[4]++;
        }
        return n;
    }
    static string Prefix(string name){
        string[] labels={"Source","Id","Path","Key","Risk","HpCost","Terrain","First","Window","Floor","Unanimous","Lethal","Unpriced","Score","Offense","Safe","IncPath","IncKey","IncRisk","IncTerrain"};
        return "\t"+name+String.Join("\t"+name,labels);
    }
    static string Details(H a,H.Result r){
        var v=Final(r);
        Need(r.valid&&v.actor==r.selected,"subject");
        return "\t"+String.Join("\t",a.targets[r.baseIndex].id,a.targets[r.selected].id,v.path,a.choices[v.path].Keys(0),
            F(v.risk),F(v.loss),v.clipped,v.first,v.window,v.floor,r.unanimous?1:0,v.lethal?1:0,v.unpriced?1:0,
            F(v.score),a.choices[r.attack.path].Keys(0),a.choices[r.defense.path].Keys(0),r.stay.path,
            a.choices[r.stay.path].Keys(0),F(r.stay.risk),r.stay.clipped);
    }
    static string Landing(H a,MotionWorld w,H.Context context,H.Result r){
        var v=Final(r);var seq=a.choices[v.path];var d=context.dynamics;
        int land=-1,at=-1,upper=0,wall=0,unsafeSteps=0;float x=0;
        for(int scenario=0;scenario<3;scenario++){
            float scale=scenario==0?1f:scenario==1?.96f:1.04f;
            var b=context.body;int where=-1,when=-1,ceilings=0,walls=0,hazards=0;
            bool left=b.floor<0;
            for(int step=1;step<=4*H.Horizon;step++){
                int key=seq.Keys(step-1);
                if((key&32)!=0&&(b.facing!=seq.dir||!b.canDash))key&=~32;
                w.Step(ref b,d,key,scale);
                if(step==H.Horizon&&scenario==0)Need(b.x==v.finishX&&b.y==v.finishY&&b.floor==v.floor,"original landing boundary");
                if(b.floor<0)left=true;
                if(when<0){
                    if(b.wall)walls++;if(b.ceiling)ceilings++;
                    if(w.Exposed(b)||(b.floor>=0&&w.decks[b.floor].harm))hazards++;
                    if(left&&b.floor>=0){where=b.floor;when=step;if(scenario==0)x=b.x;}
                }
                if(step>=H.Horizon&&(when>=0||!left))break;
            }
            if(scenario==0){land=where;at=when;upper=ceilings;wall=walls;unsafeSteps=hazards;}
            else if(where!=land||where<0)land=-2;
        }
        return String.Join("\t",land,at,F(x),upper,wall,unsafeSteps);
    }
    static void Header(TextWriter o){
        o.WriteLine("tick\troom\tversion\tform\tprior\tsupport\tair\toldFlag\tnewFlag\toldChoices\tnewChoices\tgroundJumps\tairJumps\tdrops\tdashes"+
                    Prefix("old")+Prefix("new")+"\tlanding\tfirstAt\tfirstX\tceiling\twall\tstatic");
    }
    static int Run(Stream source,TextWriter dst){
        var a=new H();MotionWorld w=null;
        int n=0,last=-1,room=0,version=0,scenes=0;Header(dst);
        using(var r=new BinaryReader(source)){
            Need(Encoding.ASCII.GetString(r.ReadBytes(8))=="SGJOIN01"&&r.ReadInt32()==H.Horizon&&r.ReadInt64()>0,"header");
            for(;;){
                int type=r.ReadByte();
                if(type==0){
                    Need(r.ReadInt32()==scenes&&r.ReadInt32()==n&&r.ReadInt32()==last&&source.Position==source.Length,"closure");
                    return n;
                }
                if(type==1){room=r.ReadInt32();version=r.ReadInt32();w=CheckJointTape.ReadWorld(r);scenes++;continue;}
                Need(type==2&&w!=null,"ordered record");
                int t=r.ReadInt32();Need(t>last&&r.ReadInt32()==room&&r.ReadInt32()==version,"scene");
                n++;last=t;
                string form=r.ReadString();int previous=r.ReadInt32(),chosen=r.ReadInt32();
                var s=CheckJointTape.Context(r,a);
                Need(r.ReadInt64()>=0&&chosen>=0&&chosen<a.targetCount,"choice");
                var original=a.Propose(s,w,chosen);CheckJointTape.Verify(r,original);
                var before=Count(a,w,s);
                Need(original.valid&&original.calls==3*before[0],"original coverage");
                // The source writer excluded transformed or unobservable actors.
                // Do not infer a positive controller readiness flag from this.
                var hypothetical=s;
                hypothetical.canJump=JumpAccess.Candidate(JumpAccess.Measured(false,false),s.body.floor>=0,s.body.airLeft,previous);
                var updated=a.Propose(hypothetical,w,chosen);var after=Count(a,w,hypothetical);
                Need(updated.valid&&updated.calls==3*after[0],"counterfactual coverage");
                if(before[0]==after[0])Need(updated.Equals(original),"irrelevant flag");
                Need(before[4]==after[4]&&after[0]-before[0]==after[1]+after[2]+after[3]-before[1]-before[2]-before[3],"factor isolation");
                dst.Write(String.Join("\t",t,room,version,form,previous,s.body.floor,s.body.airLeft,s.canJump?1:0,hypothetical.canJump?1:0,
                   before[0],after[0],after[1],after[2],after[3],after[4]));
                dst.Write(Details(a,original)+Details(a,updated)+"\t");
                dst.WriteLine((a.choices[Final(updated).path].press&16)!=0?Landing(a,w,hypothetical,updated):"-1\t-1\t0\t0\t0\t0");
            }
        }
    }
    static void Test(){
        var unknown=JumpAccess.Measured(false,false);
        Need(unknown==JumpAccess.Evidence.Unknown,"unobserved");
        Need(JumpAccess.Candidate(unknown,true,0,0),"normal form must remain eligible for simulation");
        Need(!JumpAccess.Candidate(JumpAccess.Measured(true,false),true,1,0),"measured absent");
        Need(!JumpAccess.Candidate(unknown,false,0,0)&&!JumpAccess.Candidate(unknown,true,1,16),"held or exhausted");
        var a=new H();var scene=new MotionWorld(new[]{new MotionWorld.Deck(-20,20,0)},null,null);
        var s=new H.Context{body=new MotionWorld.Body{x=0,y=0,width=.24f,height=1,facing=1,airLeft=1,floor=0,ignore=-1},
            dynamics=D.Default,health=90,reach=1.16f,dashSafety=13};
        a.Add(new H.Candidate{id=43,slot=1,deck=1,x=1,y=2.2f,half=.5f,height=1,prior=2,gapY=.6f});
        var baseline=a.Propose(s,scene,0);
        Need(baseline.best.window==0&&Count(a,scene,s)[1]==0,"old reachability");
        s.canJump=JumpAccess.Candidate(unknown,true,1,0);
        var next=a.Propose(s,scene,0);
        Need(next.best.window>0&&a.choices[next.best.path].press==16,"vertical entry");
        Need(Count(a,scene,s)[1]==3&&Count(a,scene,s)[3]==0,"ground vs drop");
        Need(Landing(a,scene,s,next).StartsWith("0\t"),"same flat landing");
        s.body.floor=-1;
        Need(Count(a,scene,s)[2]==3,"air motion");
        s.body.airLeft=0;Need(Count(a,scene,s)[2]==0,"no extra air leap");
        scene=new MotionWorld(new[]{new MotionWorld.Deck(-20,20,0,true),new MotionWorld.Deck(-20,20,-3)},null,null);
        s.body.floor=0;s.body.airLeft=1;
        a.targets[0].y=-3;
        var below=a.Propose(s,scene,0);
        Need(Count(a,scene,s)[3]==3&&a.choices[below.best.path].press==24,"thin descent");
        Need(Landing(a,scene,s,below).StartsWith("1\t"),"lower surface");
        Console.WriteLine("PASS unknown action, ground launch, air availability, hold edge, thin drop and terminal support");
    }
    static int Main(string[] args){
        try{
            if(args.Length==0){Test();return 0;}
            if(args.Length!=2)throw new ArgumentException("input, output");
            using(var file=File.OpenRead(args[0]))
            using(var table=new StreamWriter(new FileStream(args[1],FileMode.CreateNew),new UTF8Encoding(false))){
                Console.WriteLine("PASS verified joint decisions "+Run(file,table));
            }
            return 0;
        }catch(Exception e){Console.Error.WriteLine(e.Message);return 1;}
    }
}
