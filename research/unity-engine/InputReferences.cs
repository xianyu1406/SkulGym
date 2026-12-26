// Read method metadata in the installed local copy only. No assembly code is run.
using System;
using System.IO;
using Mono.Cecil;

class InputReferences {
    static string Classify(MemberReference field){
        var n=field.Name;
        if(n=="get_WasRepeated"||n=="wasRepeated")return "repeat";
        if(n=="FirstRepeatDelay"||n=="RepeatDelay"||n=="nextRepeatTime")return "deadline";
        if(n=="get_IsDoublePressed"||n=="isDoublePressed"||n=="lastPressedTime")return "double";
        if(field.DeclaringType==null||!field.DeclaringType.FullName.StartsWith("InControl."))return null;
        if(n=="get_IsPressed"||n=="get_WasPressed"||n=="get_WasReleased"||n=="get_LastState")return "button";
        return null;
    }
    static void Visit(TypeDefinition type,string file,ref int bodies){
        foreach(var m in type.Methods)if(m.HasBody){
            bodies++;
            foreach(var ins in m.Body.Instructions){
                var term=ins.Operand as MemberReference;
                if(term==null||term.DeclaringType==null)continue;
                var code=Classify(term);
                if(code!=null)Console.WriteLine(String.Join("\t",new string[]{file,code,type.FullName,m.Name,
                    ins.OpCode.Name,term.DeclaringType.FullName,term.Name,ins.Offset.ToString()}));
            }
        }
        foreach(var child in type.NestedTypes)Visit(child,file,ref bodies);
    }
    public static void Main(string[] args){
        Console.OutputEncoding=new System.Text.UTF8Encoding(false);
        foreach(var file in args){
            using(var lib=AssemblyDefinition.ReadAssembly(file)){
                int methods=0;
                string name=Path.GetFileName(file);
                foreach(var module in lib.Modules)foreach(var type in module.Types)Visit(type,name,ref methods);
                Console.WriteLine(name+"\t#\t"+methods);
            }
        }
    }
}
