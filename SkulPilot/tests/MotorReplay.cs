using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using SkulGym;

// Replay archived observations causally. Never fit or look ahead across a
// missing control. Retain commanded motion even if the actor did not respond.
class MotorReplay {
    struct Measurement {
        internal long n;
        internal double first,forward,priorSse,adaptSse;
        internal void Add(float a,float b,float observed){
            n++;double u=Math.Abs(a-observed),v=Math.Abs(b-observed);
            first+=u;forward+=v;priorSse+=u*u;adaptSse+=v*v;
        }
        internal void Print(string role,string form){
            Console.WriteLine("{0}\t{1}\t{2}\t{3:R}\t{4:R}\t{5:R}\t{6:R}",role,form,n,first,forward,priorSse,adaptSse);
        }
    }
    static readonly Dictionary<string,Measurement> rows=new Dictionary<string,Measurement>();
    static int n;
    static void Check(bool b){if(!b)throw new Exception("check "+n);n++;}
    static void Push(string what,string form,float a,float b,float observed){
        string label=what+"\t"+form;
        Measurement m;rows.TryGetValue(label,out m);
        m.Add(a,b,observed);rows[label]=m;
    }
    static void Test(){
        var z=new MotionFeedback();
        var c=new MotorFrame{form="held",tick=0,room=2,valid=true,ground=true};
        z.Observe(c,0);var initial=z.Estimate();
        for(int i=1;i<=60;i++){
            c.held=2;c.x+=.12f;c.tick=i;z.Observe(c,2);
            Check(z.Estimate().walk>=initial.walk-.0001f&&z.Estimate().walk<.121f);
        }
        Check(Math.Abs(z.Estimate().walk-.12f)<.0001f);
        c.form="new";c.tick++;z.Observe(c,2);Check(z.Estimate().strides==0);
        c.tick+=3;c.x+=.10f;z.Observe(c,2);Check(z.Estimate().strides==0);
        c.tick++;c.held=1;c.x+=.10f;z.Observe(c,2);Check(z.Estimate().strides==0);
        c.room++;c.tick++;c.held=2;c.x+=.10f;z.Observe(c,2);Check(z.Estimate().strides==0);
        c.tick++;c.wall=true;c.x+=.10f;z.Observe(c,2);Check(z.Estimate().strides==0);
        c.form="held";c.tick++;z.Observe(c,2);Check(Math.Abs(z.Estimate().walk-.12f)<.0001f);
        z.Reset();Check(z.Estimate().strides==0);
        c.form="unit";c.tick=0;c.ready=true;c.heading=1;c.held=1;c.x=0;c.wall=false;
        z.Observe(c,0);
        for(int i=1;i<=15;i++){
            c.dashing=i<=14;c.tick=i;c.x-=.2f;c.held=i==1?34:1;z.Observe(c,c.held);
        }
        Check(z.Estimate().observedDash==1);
        c.tick++;c.valid=false;z.Observe(c,2);Check(z.Estimate().strides==0);
        z.Reset();c.valid=true;c.tick=0;c.held=1;c.vx=0;c.dashing=false;z.Observe(c,1);
        for(int i=1;i<15;i++){c.tick++;z.Observe(c,1);}
        Check(z.ResponseGain(c,1)<.2f&&z.Estimate().strides==0);
        c.vx=-.0833f;Check(z.ResponseGain(c,1)>.99f);
        Console.WriteLine("checks\t"+n);
    }
    static int I(string s){return int.Parse(s,CultureInfo.InvariantCulture);}
    static float F(string s){return float.Parse(s,CultureInfo.InvariantCulture);}
    static void Read(string file){
        byte[] buttons=File.ReadAllBytes(Path.Combine(Path.GetDirectoryName(file),"actions.bin"));
        var z=new MotionFeedback();int count=0,miss=0,absent=0;int priorMask=0;
        var last=new MotorFrame();var prior=MotionFeedback.Dynamics.Default;
        var d=prior;
        using(var f=new StreamReader(file)){
            string[] keys=f.ReadLine().Split('\t');
            if(keys.Length<37||keys[36]!="head"||keys[19]!="mask")throw new InvalidDataException("header");
            string line;
            while((line=f.ReadLine())!=null){
                var a=line.Split('\t');if(a.Length!=keys.Length)throw new InvalidDataException("row");
                var c=new MotorFrame{tick=I(a[0]),room=I(a[1]),held=I(a[18]),heading=I(a[34]),form=a[36],
                    x=F(a[3]),y=F(a[4]),vx=F(a[5])/60f,air=keys.Length>=44?I(a[38]):0,vy=F(a[6])/60f,width=F(a[7]),height=F(a[8]),surface=I(a[24]),
                    ground=a[9]=="1",wall=a[10]=="1"||a[11]=="1",ceiling=a[12]=="1",dashing=a[14]=="1",ready=a[13]=="1",
                    valid=keys.Length>43?a[37]=="262143"&&a[42]=="0"&&a[43]=="1":a[20]=="1"};
                if(keys.Length<=43)absent++;
                if(BitConverter.ToInt32(buttons,c.tick*4)!=I(a[19]))throw new InvalidDataException("command");
                if(c.tick>0&&c.held!=BitConverter.ToInt32(buttons,c.tick*4-4)){miss++;c.valid=false;}
                // d is frozen before observing c, which is the label.
                bool ok=c.valid&&last.valid&&last.tick+1==c.tick&&c.room==last.room&&c.form==last.form&&
                    c.held==priorMask&&!last.dashing&&Math.Abs(last.width-c.width)<.03f&&Math.Abs(last.height-c.height)<.04f;
                if(ok&&(priorMask&~(3|8|16))==0){
                    int side=MotionFeedback.Sign(priorMask);
                    bool launch=(priorMask&16)!=0&&(last.held&16)==0;
                    bool drop=launch&&last.ground&&(priorMask&8)!=0;
                    if(side!=0){
                        float pred=last.ground?d.walk:d.air;
                        float shortcut=Math.Max(.078f,Math.Min(.115f,Math.Abs(last.vx)));
                        if(shortcut<.080f)shortcut=5f/60;
                        Push("adaptive",c.form,side*prior.walk,z.ForecastX(last,priorMask),c.x-last.x);
                        Push("carry",c.form,side*prior.walk,last.vx,c.x-last.x);
                        Push("local_speed",c.form,side*prior.walk,side*shortcut,c.x-last.x);
                        Push("response",c.form,side*prior.walk,side*pred*z.ResponseGain(last,priorMask),c.x-last.x);
                        Push("lateral",c.form,side*prior.walk,side*pred,c.x-last.x);
                        if(!last.wall&&!last.ceiling&&(last.held&~(3|8|16))==0)
                            Push("free_before",c.form,side*prior.walk,side*pred,c.x-last.x);
                    }
                    if(launch||!last.ground){
                        Push(drop?"drop":launch?"jump":"vertical",c.form,
                            (drop?-prior.drop:launch?prior.launch:last.vy)-prior.g,
                            (drop?-d.drop:launch?d.launch:last.vy)-d.g,c.y-last.y);
                    }
                }
                z.Observe(c,priorMask);d=z.Estimate();last=c;priorMask=I(a[19]);count++;
            }
        }
        Console.WriteLine("observed\t"+count+"\t"+miss+"\t"+absent);
        foreach(var kv in rows){var k=kv.Key.Split('\t');kv.Value.Print(k[0],k[1]);}
    }
    public static int Main(string[] args){
        CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
        Test();if(args.Length>0)Read(args[0]);return 0;
    }
}
