// Read-only metadata inventory. No assembly method is run or rewritten.
using System;
using System.Collections.Generic;
using System.IO;
using Mono.Cecil;
class ClockInventory {
    static string Domain(MethodReference call) {
        string t=call.DeclaringType.FullName,k=call.Name;
        if(t=="UnityEngine.Time") {
            if(k.Contains("realtimeSinceStartup"))return "wall";
            if(k.IndexOf("unscaled",StringComparison.OrdinalIgnoreCase)>=0)return "unscaled";
            if(k.Contains("fixed")||k.Contains("Fixed"))return "fixed";
            if(k.Contains("capture")||k.Contains("Scale")||k.Contains("maximumDelta"))return "control";
            return "simulation";
        }
        if(t=="UnityEngine.AudioSettings"&&k.Contains("dspTime"))return "audio";
        if(t=="UnityEngine.WaitForSecondsRealtime"||t=="UnityEngine.Animator"&&k.Contains("updateMode"))return "realtime_or_mode";
        if(t=="System.Diagnostics.Stopwatch"||t=="System.Threading.Thread"&&k=="Sleep"||
           t=="System.Environment"&&k.Contains("TickCount")||
           (t=="System.DateTime"||t=="System.DateTimeOffset")&&(k.Contains("Now")||k.Contains("Today")))return "wall";
        if(t=="UnityEngine.Application"&&k.Contains("targetFrameRate")||t=="UnityEngine.QualitySettings"&&k.Contains("vSync"))return "control";
        if(t=="UnityEngine.Random"||t=="System.Random")return "random";
        return null;
    }
    static void Visit(string label,TypeDefinition t) {
        foreach(var m in t.Methods) if(m.HasBody){
            foreach(var i in m.Body.Instructions){
                var other=i.Operand as MethodReference;if(other==null)continue;
                var tag=Domain(other);if(tag==null)continue;
                Console.WriteLine(label+"\t"+tag+"\t"+t.FullName+"\t"+m.Name+"\t"+other.DeclaringType.FullName+"."+other.Name);
            }
        }
        foreach(var q in t.NestedTypes)Visit(label,q);
    }
    public static void Main(string[] args){
        Console.OutputEncoding=new System.Text.UTF8Encoding(false);
        foreach(var p in args){
            var a=AssemblyDefinition.ReadAssembly(p);
            foreach(var t in a.MainModule.Types)Visit(Path.GetFileName(p),t);
            a.Dispose();
        }
    }
}
