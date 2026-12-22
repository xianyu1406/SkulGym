"""Wire change only. The state schema is from the frozen plugin's public fields."""
from build_probe import *
def write_source():
    schema=read(here/'state_schema.json')
    must(len(schema)==len({k for k,v in schema})==368,'expected public fields')
    text="""using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using UnityEngine;
namespace SkulGym{
    internal static class StateWire {
        static readonly MemoryStream memory=new MemoryStream(32768);
        static readonly BinaryWriter writer=new BinaryWriter(memory,Encoding.UTF8);
        static readonly string mode=Environment.GetEnvironmentVariable("LAB_WIRE")??"text";
        static StreamWriter timing;
        static void Put(string text){
            if(String.IsNullOrEmpty(text)){writer.Write(0);return;}
            byte[] data=Encoding.UTF8.GetBytes(text);writer.Write(data.Length);writer.Write(data);
        }
        static void Pack(State s){
            memory.SetLength(0);memory.Position=0;
            writer.Write(0x57495231);writer.Write(0xSCHEMA);writer.Write(368);
"""
    text=text.replace('0xSCHEMA','0x'+sha(here/'state_schema.json')[:7])
    for name,t in schema:
        import re
        must(re.fullmatch('[a-zA-Z][A-Za-z0-9_]*',name) and t.rstrip('[]')in ('String','Single','Int32','Int64','Boolean'),'type')
        method='Put'if t.startswith('String')else'writer.Write'
        if t.endswith('[]'):
            text+='            if(s.%s==null)writer.Write(0);else{writer.Write(s.%s.Length);foreach(var v in s.%s)%s(v);}\n'%(name,name,name,method)
        else:text+='            %s(s.%s);\n'%(method,name)
    return text+"""            writer.Flush();
        }
        internal static void Emit(State state,Job job,ref string raw){
            if(mode!="text" && mode!="dual" && mode!="bin")throw new InvalidOperationException("wire mode");
            if(timing==null){
                timing=new StreamWriter(File.Open(Path.Combine(Environment.GetEnvironmentVariable("PILOT_LOG"),"wire.tsv"),FileMode.CreateNew),new UTF8Encoding(false),65536);
                timing.WriteLine("frame\\tjsonTicks\\tbinTicks\\tjsonChars\\tbinBytes\\tfrequency");
            }
            var a=Stopwatch.GetTimestamp();string text=mode=="bin"?null:JsonUtility.ToJson(state);
            var b=Stopwatch.GetTimestamp();
            if(mode!="text"){
                Pack(state);job.payload=memory.ToArray();
                raw=raw.Substring(0,raw.Length-1)+",\\"wireBytes\\":"+job.payload.Length+"}";
            }
            var c=Stopwatch.GetTimestamp();
            if(text!=null)raw=raw.Substring(0,raw.Length-1)+",\\"state\\":"+text+"}";
            timing.WriteLine(state.frame+"\\t"+(b-a)+"\\t"+(c-b)+"\\t"+(text==null?0:text.Length)+"\\t"+(job.payload==null?0:job.payload.Length)+"\\t"+Stopwatch.Frequency);
        }
        internal static void Close(){if(timing!=null){timing.Dispose();timing=null;}}
    }
}
"""
def wire(build):
    src=build/'src';orig=envroot('SKUL_LAB')/'stage9b/src'
    for name in ('Readout.cs','Strategy.cs','AgentLink.cs'):shutil.copyfile(orig/name,src/name)
    p=src/'Protocol.cs';s=p.read_text(encoding='utf8')
    s=after(s,'internal string raw, result;','\n        internal byte[] payload;')
    s=after(s,'s.Write(data,0,data.Length);','\n                                if(j.payload!=null)s.Write(j.payload,0,j.payload.Length);')
    p.write_text(s,encoding='utf8',newline='\n')
    p=src/'AgentLink.cs';s=p.read_text(encoding='utf-8-sig')
    s=replace(s,'raw=raw.Substring(0,raw.Length-1)+",\\"state\\":"+JsonUtility.ToJson(snapshot)+"}";','StateWire.Emit(snapshot,active,ref raw);')
    s=before(s,'Pilot.Close();Reply();quitting=true;','StateWire.Close();')
    s=before(s,'if(channel!=null)channel.Close();Pilot.Close();','StateWire.Close();')
    p.write_text(s,encoding='utf8',newline='\n')
    (src/'StateWire.cs').write_text(write_source(),encoding='utf8',newline='\n')
if __name__=='__main__':make(sys.argv[1],wire)
