// Compile alongside the original MotionFeedback and DepartureFeedback.
// Read only the controls used for the published diagnostics, never a live game.
using System;
using System.IO;
using System.Collections.Generic;
using System.Globalization;
using SkulGym;

class ReplayExecution {
    static int Int(string s){return int.Parse(s, CultureInfo.InvariantCulture);}
    static float Num(string s){return float.Parse(s, CultureInfo.InvariantCulture);}
    static string F(float v){return v.ToString("R", CultureInfo.InvariantCulture);}
    static int Field(string[] heading,string field){
        int i=Array.IndexOf(heading,field);
        if(i<0||Array.LastIndexOf(heading,field)!=i)
            throw new InvalidDataException("Ambiguous column "+field);
        return i;
    }
    static void Read(string folder,string tag){
        byte[] tape=File.ReadAllBytes(Path.Combine(folder,"actions.bin"));
        if(tape.Length==0||tape.Length%4!=0)throw new InvalidDataException("Tape");
        var narrow=new DepartureFeedback();
        var wide=new DepartureFeedback();
        int previous=-1;bool wasRequested=false;
        using(var data=new StreamReader(Path.Combine(folder,"steering.tsv"))){
            string[] h=data.ReadLine().Split('\t');
            int tick=Field(h,"tick"),room=Field(h,"room"),form=Field(h,"head"),held=Field(h,"held"),
                y=Field(h,"y"),ground=Field(h,"ground"),ceiling=Field(h,"ceiling"),
                sampled=Field(h,"sampled"),ready=Field(h,"actorReady"),hp=Field(h,"shownHp"),
                width=Field(h,"width"),height=Field(h,"height"),mask=Field(h,"mask"),
                requested=Field(h,"requested"),locked=Field(h,"inputLock"),phase=Field(h,"action");
            int live=Array.IndexOf(h,"chance");
            if(live>=0)Field(h,"chance");
            string row;
            while((row=data.ReadLine())!=null){
                string[] x=row.Split('\t');
                int t=Int(x[tick]),buttons=Int(x[mask]);
                if(x.Length!=h.Length||t<=previous||t>=tape.Length/4||BitConverter.ToInt32(tape,4*t)!=buttons)
                    throw new InvalidDataException("Order or control");
                var obs=new MotorFrame{
                    tick=t,room=Int(x[room]),form=x[form],held=Int(x[held]),y=Num(x[y]),
                    ground=x[ground]=="1",ceiling=x[ceiling]=="1",
                    valid=x[sampled]=="262143"&&x[locked]=="0"&&x[ready]=="1"&&
                        Num(x[height])>.2f&&Num(x[width])>.04f&&Num(x[hp])>0
                };
                int issued=t>0?BitConverter.ToInt32(tape,4*t-4):0;
                // Only affects the observer's update. No control is written.
                narrow.Observe(obs,x[phase],wasRequested?issued:0);
                wide.Observe(obs,x[phase],issued);
                wasRequested=x[requested]=="1";previous=t;
                if(wasRequested&&obs.ground&&(buttons&16)!=0&&(obs.held&16)==0&&(buttons&~27)==0&&obs.valid&&!obs.ceiling){
                    Console.WriteLine(String.Join("\t",tag,t,buttons,F(narrow.Chance),F(wide.Chance),
                       narrow.Count,wide.Count,live>=0?x[live]:""));
                }
            }
        }
    }
    public static int Main(string[] args){
        if(args.Length<2)throw new ArgumentException("Input root and at least one stream");
        if(!BitConverter.IsLittleEndian)throw new PlatformNotSupportedException("Little-endian command tape");
        CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
        var seen=new HashSet<string>();
        Console.WriteLine("episode\ttick\tmask\tnarrow\twide\tnarrowCount\twideCount\tlive");
        for(int i=1;i<args.Length;i++){
            string s=args[i];
            if(!System.Text.RegularExpressions.Regex.IsMatch(s,@"\A[a-z0-9_]+\z")||!seen.Add(s))
                throw new ArgumentException("Stream tag");
            Read(Path.Combine(args[0],s,"play-0001"),s);
        }
        return 0;
    }
}
