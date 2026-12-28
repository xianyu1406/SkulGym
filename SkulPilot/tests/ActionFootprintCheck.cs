using System;
using System.IO;
using System.Globalization;
using SkulGym;
using Motion=SkulGym.ActionFootprint;

internal static class ActionFootprintCheck {
    static int verified;
    static void Need(bool success,string what) {
        if(!success)throw new Exception(what);
        verified++;
    }
    static Motion.Body Body(int at,string role,float x,bool ground){
        Motion.Body v=new Motion.Body();
        v.tick=at;v.room=2;v.version=3;v.current=role;v.ground=ground;
        v.facing=-1;v.half=.2f;v.x=x;v.ready=true;v.sampled=Motion.AllInputs;
        return v;
    }
    static Motion.Result Example(Motion model,int start,float travel,bool ground,int fault){
        Motion.Result answer=new Motion.Result();
        int key=0;
        for(int j=0;j<=8;j++){
            var b=Body(start+j,j>0&&fault!=1?"next":"current",4f+travel*j/8f,ground);
            b.held=key;key=j==0?513:0;
            if(j==4){
                if(fault==2)b.version++;
                if(fault==3)b.ready=false;
                if(fault==4)b.held++;
                if(fault==5)b.sampled=0;
                if(fault==6)b.current="third";
                if(fault==7)b.room++;
                if(fault==8)b.x=Single.NaN;
                if(fault==9)continue;
                if(fault==10)key=513;
            }
            var completion=model.Finish(b,key);
            if(completion.status!=0)answer=completion;
        }
        return answer;
    }
    static void Checks(){
        var memory=new Motion();
        foreach(int direction in new int[]{-1,1}){
            for(int g=0;g<=1;g++){
                bool floor=g==1;
                memory.Reset();
                var pose=Body(100,"current",direction>0?1:4,false);pose.facing=direction;
                var pred=memory.Predict(pose,"next",direction,1,4);
                Need(!pred.warning&&pred.n==0,"no examples");
                for(int i=0;i<10;i++){
                    var result=Example(memory,i*10,.7f,floor,0);
                    Need(result.status==1&&result.sample.ground==floor&&result.role=="next","readback");
                    pred=memory.Predict(pose,"next",direction,1,4);
                    Need(pred.miss==i+1&&pred.n==i+1&&pred.ground==(floor?i+1:0),"evidence");
                    Need(pred.warning==(i>0),"denominator");
                    if(i>0)Need(Math.Abs(pred.dx+.7f*direction)<1e-5f,"orientation");
                }
                Need(memory.Predict(pose,"other",direction,1,4).n==0,"wrong role");
                pose.tick=98;
                Need(memory.Predict(pose,"next",direction,1,4).n==9,"future");
                pose.tick=100;pose.x=2;
                Need(!memory.Predict(pose,"next",direction,1,4).warning,"wide");
                pose.x=direction>0?1:4;
                Need(!memory.Predict(pose,"next",0,1,4).warning,"missing direction");
                pose.ground=true;
                Need(!memory.Predict(pose,"next",direction,1,4).warning,"not in flight");
                pose.ground=false;pose.x=-3;
                Need(!memory.Predict(pose,"next",direction,1,4).warning,"already outside");
            }
        }
        for(int issue=1;issue<=10;issue++){
            memory.Reset();
            var status=Example(memory,0,.7f,true,issue);
            Need(status.status<0,"bad evidence "+issue);
            Need(memory.Predict(Body(10,"current",4,false),"next",-1,1,4).n==0,"unsafe use");
        }
        memory.Reset();
        Example(memory,0,0,true,0);Example(memory,10,.8f,true,0);
        var before=memory.Predict(Body(20,"current",4,false),"next",-1,1,4);
        Need(!before.warning&&Math.Abs(before.dx-.4f)<1e-5,"median tie");
        Example(memory,20,.5f,false,0);
        Need(memory.Predict(Body(30,"current",4,false),"next",-1,1,4).warning,"two of three");
    }
    static int I(string s){return Int32.Parse(s,CultureInfo.InvariantCulture);}
    static float F(string s){return Single.Parse(s,CultureInfo.InvariantCulture);}
    static void Replay(string path){
        int session=-1,queries=0,accepted=0;
        var m=new Motion();
        foreach(string row in File.ReadLines(path)){
            string[] c=row.Split('\t');
            if(c.Length!=21)throw new InvalidDataException("schema");
            int k=I(c[0]);
            if(k!=session){
                Need(k==session+1,"sequence");session=k;m.Reset();
            }
            var b=Body(I(c[1]),c[2],F(c[3]),I(c[4])==1);
            b.half=F(c[5]);b.facing=I(c[6]);b.room=I(c[7]);b.version=I(c[8]);b.held=I(c[9]);b.sampled=I(c[10]);b.ready=I(c[11])==1;
            int key=I(c[12]);
            if(c[13]=="1"){
                var e=m.Predict(b,c[14],I(c[15]),F(c[16]),F(c[17]));
                Console.WriteLine(String.Join("\t","Q",session,b.tick,e.n,e.ground,e.miss,e.overlap?1:0,e.warning?1:0,e.last,e.dx.ToString("R",CultureInfo.InvariantCulture)));
                queries++;
            }
            var result=m.Finish(b,key);
            if(result.status==1){
                Console.WriteLine(String.Join("\t","R",session,result.tick,result.role,result.sample.relative.ToString("R",CultureInfo.InvariantCulture)));
                accepted++;
            }
            Need(I(c[18])==result.status,"completion");
            if(result.status==1)Need(c[19]==result.role&&Math.Abs(F(c[20])-result.sample.relative)<.00002f,"reconstruction");
        }
        Console.WriteLine(String.Join("\t","checked",verified,session+1,queries,accepted));
    }
    static int Main(string[] args){
        try{
            Checks();
            if(args.Length==0)Console.WriteLine("action checks "+verified);
            else if(args.Length==2&&args[1]=="2")Replay(args[0]);
            else throw new ArgumentException("expected a local trace and schema 2");
            return 0;
        }catch(Exception e){Console.Error.WriteLine(e.ToString());return 1;}
    }
}
