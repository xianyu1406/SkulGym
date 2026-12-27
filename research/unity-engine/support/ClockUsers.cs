// Aggregate call sites by metadata token in the local compatible Unity game.
// Does not load game code into the runtime or export any executable or clip.
using System;
using System.IO;
using System.Collections.Generic;
using System.Text;
using Mono.Cecil;
using Mono.Cecil.Cil;
class ClockUsers {
    static readonly HashSet<string> focus=new HashSet<string>{
        "AudioSettings.get_dspTime","AudioSettings.get_outputSampleRate","AudioClip.get_length",
        "AudioClip.get_loadState","AudioSource.get_time","AudioSource.get_timeSamples",
        "AudioSource.get_isPlaying","AudioSource.PlayScheduled","AudioListener.get_pause",
        "AudioSource.SetScheduledEndTime","AudioSource.SetScheduledStartTime",
        "Input.get_anyKey","Input.get_anyKeyDown","Time.get_realtimeSinceStartup"
    };
    static string Field(string x){return (x??"").Replace('\t',' ').Replace('\r',' ').Replace('\n',' ');}
    public static void Main(string[] args){
        if(args.Length!=2||Path.GetFileName(args[0])!="Assembly-CSharp.dll")throw new Exception("local assembly only");
        int methods=0,calls=0,sites=0;
        using(var assembly=AssemblyDefinition.ReadAssembly(args[0]))
        using(var writer=new StreamWriter(File.Open(args[1],FileMode.CreateNew,FileAccess.Write,FileShare.Read),new UTF8Encoding(false))){
            writer.WriteLine("kind\ttype\tmethod\toffset\tapi");
            foreach(var t in assembly.MainModule.GetTypes())foreach(var m in t.Methods){
                if(!m.HasBody)continue;
                methods++;
                foreach(var ins in m.Body.Instructions){
                    if(ins.OpCode!=OpCodes.Call&&ins.OpCode!=OpCodes.Callvirt)continue;
                    calls++;
                    var f=ins.Operand as MethodReference;
                    if(f==null||f.DeclaringType.Namespace!="UnityEngine")continue;
                    string name=f.DeclaringType.Name+"."+f.Name;
                    if(!focus.Contains(name))continue;
                    sites++;writer.WriteLine("site\t"+Field(t.FullName)+"\t"+Field(m.Name)+"\t"+ins.Offset+"\t"+Field(name));
                }
            }
            writer.WriteLine("totals\t"+methods+"\t"+calls+"\t"+sites+"\t-");
        }
        Console.WriteLine("methods "+methods+" calls "+calls+" watched "+sites);
    }
}
