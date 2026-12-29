using System;
using System.IO;
using System.Globalization;
using SkulGym;

// Pure decision tests, plus optional binary rows from a recorded engine readback.
// Three raw single-precision seconds, a Boolean for non-time eligibility and
// Booleans for the expected baseline, longer and shorter conditions.
internal static class CheckReceiptDelay {
    static int checks;
    static void Need(bool okay,string label){
        if(!okay)throw new Exception(label);
        checks++;
    }
    static void One(float start,float received,float now,bool legal,bool a,bool b,bool c){
        float old=ReceiptDelay.Reference(false,false,start,received,now);
        float full=ReceiptDelay.Reference(true,false,start,received,now);
        float shorter=ReceiptDelay.Reference(false,true,start,received,now);
        Need(old==start&&full==received,"known instants");
        Need(shorter==start||shorter==received,"timestamp source");
        Need(a==(legal&&now-old>=.209f),"baseline");
        Need(b==(legal&&now-full>=.209f),"extended");
        Need(c==(legal&&now-shorter>=.209f),"extra");
        Need((!c||a)&&(!b||c),"monotonicity");
    }
    static void Reject(float a,float b,float n,bool both){
        bool rejected=false;
        try{ReceiptDelay.Reference(both,true,a,b,n);}
        catch(ArgumentException){rejected=true;}
        Need(rejected,"invalid input accepted");
    }
    static void Exercise(string mode,string destination,int[] ages){
        Directory.CreateDirectory(destination);
        Environment.SetEnvironmentVariable("GYM_USE_CLOCK",mode);
        UseCompletion.Start(destination);
        try{
            UseCompletion.Begin(1,1,0,262143);
            Need(UseCompletion.Origin(1,-40,0,-60f,1f)==-60f,"no earlier action");
            UseCompletion.Issued(1,1,2048,71);
            UseCompletion.Returned(1,71);
            UseCompletion.Sampled(1,1.04f);
            UseCompletion.Begin(2,1,2048,262143);
            int step=2;
            foreach(int age in ages){
                step+=20;
                float t=1f+age/1000f;
                UseCompletion.Begin(step,1,0,262143);
                float k=UseCompletion.Origin(step,1,0,1f,t);
                bool expected=age>=209&&(mode=="observe"||(t-1.04f)>=(mode=="receipt"?.2f:.209f));
                Need((t-k>=.209f)==expected,"loop boundary "+mode+" "+age);
            }
        }finally{UseCompletion.End();}
        Need(File.ReadAllLines(Path.Combine(destination,"use-feedback.tsv")).Length==ages.Length+2,"trace closure");
    }
    public static int Main(string[] args){
        Reject(1,1.1f,1.5f,true);
        Reject(1,.1f,1.5f,false);
        Reject(1,1.1f,1,false);
        Reject(1,Single.NaN,1.1f,false);
        Reject(1,1,Single.PositiveInfinity,false);
        foreach(float start in new float[]{0,15.25f,1000.5f,7200f}){
            for(int gap=0;gap<=360;gap++){
                float t=start+gap*.001f;
                for(int offset=0;offset<=gap;offset+=3){
                    float stamp=start+offset*.001f;
                    bool a=t-start>=.209f;
                    One(start,stamp,t,true,a,a&&t-stamp>=.209f,a&&t-stamp>=.2f);
                    One(start,stamp,t,false,false,false,false);
                }
            }
        }
        int inputs=0;
        if(args.Length>0){
            using(var data=new BinaryReader(File.OpenRead(args[0]))){
                while(data.BaseStream.Position<data.BaseStream.Length){
                    One(data.ReadSingle(),data.ReadSingle(),data.ReadSingle(),data.ReadBoolean(),data.ReadBoolean(),
                        data.ReadBoolean(),data.ReadBoolean());
                    inputs++;
                }
            }
        }
        if(args.Length>1){
            if(Directory.Exists(args[1]))throw new IOException("new fixture directory required");
            foreach(string mode in new string[]{"observe","apply","receipt"})
                Exercise(mode,Path.Combine(args[1],mode),new int[]{205,210,233,239,242,246,257});
        }
        Console.WriteLine("PASS "+checks+" checks, "+inputs+" measured proposals");
        return 0;
    }
}
