using System;
using System.IO;
using System.Globalization;
using SkulGym;
using Model=SkulGym.DashResponse;
using D=SkulGym.MotionFeedback.Dynamics;
using B=SkulGym.MotionWorld.Body;
using Deck=SkulGym.MotionWorld.Deck;

class CheckDashResponse {
    static int verified;
    static void Need(bool ok,string msg){
        if(!ok)throw new InvalidDataException(msg);
        verified++;
    }
    static void Near(float x,float y,string msg){Need(Math.Abs(x-y)<.00003f,msg);}
    static void Reject(Action a){
        try{a();}
        catch(ArgumentException){verified++;return;}
        catch(InvalidOperationException){verified++;return;}
        throw new Exception("invalid input accepted");
    }
    static float[] Motion(){return new[]{0f,.30f,.65f,.98f,1.22f,1.44f,1.63f,1.74f};}
    static Model.Sample Sequence(Model model,int start,int dir,bool ground,int bad){
        var shape=Motion();
        for(int j=0;j<=shape.Length+1;j++){
            var z=new Model.Observation();
            var f=new MotorFrame{tick=start+j,form="one",room=2,heading=dir,held=j==1?32:0,ready=j==0,
                valid=true,ground=ground,dashing=j>0&&j<=3,height=1,width=.2f};
            if(j>0)f.x=dir*shape[Math.Min(j,shape.Length)-1];
            f.y=ground?0:7;if(j>5&&!ground){f.vy=-(j-5)*.01f;f.y-=.005f*(j-5)*(j-4);}
            z.action=j>0&&j<=shape.Length;z.geometry=4;
            int mask=f.held;
            if(j==3){
                if(bad==1)f.wall=true;
                if(bad==2)f.ceiling=true;
                if(bad==3)f.held=1;
                if(bad==4)f.valid=false;
                if(bad==5)f.form="two";
                if(bad==6)f.room++;
                if(bad==7)z.geometry++;
                if(bad==8)f.held=mask=64;
                if(bad==9)z.hurt=7;
                if(bad==10)continue;
                if(bad==11)f.x+=10;
                if(bad==12)f.held=mask=32;
            }
            z.frame=f;
            var output=model.Observe(z,mask);
            if(j==shape.Length+1)return output;
            Need(output==null,"premature");
        }
        throw new Exception("horizon");
    }
    static void Test(){
        foreach(int dir in new[]{1,-1}){
            var m=new Model();
            Need(Sequence(m,0,dir,true,0).hold==0,"floor");
            Need(Sequence(m,15,dir,true,0).hold==0&&m.Forecast("one",25)==null,"floor cannot infer hold");
            var sample=Sequence(m,30,dir,false,0);
            Need(sample.hold==5&&sample.through==39,"air hold");
            Need(m.Forecast("one",39)==null,"same observation");
            var q=m.Forecast("one",40);
            Need(q.hold==5&&q.count==3&&q.air==1,"both phases");
            Need(m.Forecast("two",42)==null,"unseen actor");
            Reject(delegate{m.Forecast("one",38);});
            var d=D.Default;d.Calibrate(q.offset,q.hold);
            var empty=new MotionWorld(new Deck[0],null,null);
            B b=new B{x=0,y=10,vy=.16f,canDash=true,floor=-1,facing=dir,ignore=-1,width=.25f,height=1};
            for(int i=0;i<8;i++){
                empty.Step(ref b,d,i==0?32:0);
                Near(b.x,dir*q.offset[i],"displacement");
                int falling=Math.Max(0,i+1-5);
                Near(b.y,10f-falling*(falling+1)*d.g*.5f,"recovery");
                Need(b.dashLeft==7-i,"action clock");
            }
            Need(b.vy<0,"gravity");
            var wall=new MotionWorld(new Deck[0],new[]{-5f,40f,dir*1.1f,3f},null);
            b=new B{y=10,canDash=true,floor=-1,facing=dir,ignore=-1,width=.2f,height=1};
            for(int i=0;i<8;i++)wall.Step(ref b,d,i==0?32:0);
            Need(dir*b.x>0&&dir*b.x<.91f,"wall retained");
            var floor=new MotionWorld(new[]{new Deck(-3,3,0)},null,null);
            b=new B{y=.25f,canDash=true,floor=-1,facing=dir,ignore=-1,width=.2f,height=1};
            for(int i=0;i<19;i++)floor.Step(ref b,d,i==0?32:0);
            Need(b.floor==0&&Math.Abs(b.y)<.001f,"landing");
            m.Reset();
            Need(m.Accepted==0&&m.Forecast("one",300)==null,"no history");
            for(int fault=1;fault<=12;fault++){
                m.Reset();Need(Sequence(m,0,dir,false,fault)==null&&m.Accepted==0,"disrupted "+fault);
            }
        }
        var v=D.Default;
        Reject(delegate{v.Calibrate(Motion(),9);});
        Reject(delegate{v.Calibrate(null,3);});
        Reject(delegate{v.Calibrate(new[]{1f,2f,Single.NaN,3f,4f},1);});
        var x=new Model();
        for(int i=0;i<10;i++){
            var a=Motion();Need(x.Store("fresh",i*15,i*15+10,5,a),"recording");a[0]=-4;
        }
        var t=x.Forecast("fresh",160);
        Need(t.offset[0]==0&&t.count==5&&t.times[0]==75,"bounded and immutable");
    }
    static void Replay(string file){
        int run=-1;var m=new Model();int compared=0,ready=0;
        foreach(var row in File.ReadLines(file)){
            string[] p=row.Split('\t');Need(p.Length==9,"schema");
            int k=Int32.Parse(p[0]);
            if(run!=k){Need(run<k,"run order");run=k;m.Reset();}
            string form=p[1];
            int t=Int32.Parse(p[2]),end=Int32.Parse(p[3]),hold=Int32.Parse(p[4]);
            var selected=m.Forecast(form,t);
            if(p[5]=="1"){
                compared++;if(selected!=null)ready++;
                string[] expected=p[6].Length>0?p[6].Split(','):new string[0];
                Need((selected!=null)==(expected.Length>0),"availability");
                if(selected!=null){
                    Need(selected.hold==Int32.Parse(p[7])&&selected.count==expected.Length,"counts");
                    var values=new string[selected.offset.Length];
                    for(int j=0;j<selected.count;j++)Need(selected.times[j]==Int32.Parse(expected[j]),"source time");
                    for(int j=0;j<values.Length;j++)values[j]=selected.offset[j].ToString("R",CultureInfo.InvariantCulture);
                    Console.WriteLine(String.Join("\t",run,t,selected.hold,String.Join(",",values)));
                }
            }
            float[] positions=Array.ConvertAll(p[8].Split(','),s=>Single.Parse(s,CultureInfo.InvariantCulture));
            m.Store(form,t,end,hold,positions);
        }
        Console.WriteLine(String.Join("\t","checked",verified,compared,ready));
    }
    static int Main(string[] args){
        try{
            Test();
            if(args.Length==0)Console.WriteLine("Motion checks "+verified);
            else if(args.Length==2&&args[1]=="2")Replay(args[0]);
            else throw new ArgumentException("one local table, schema 2");
            return 0;
        }catch(Exception e){Console.Error.WriteLine(e);return 1;}
    }
}