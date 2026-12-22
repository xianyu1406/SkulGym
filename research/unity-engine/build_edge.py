"""Replay only two measured clock settings. No state or physical counter corrections."""
from build_alignment import *

def edge(build):
    align(build)
    src=build/'src'
    def align_control(s):
        s=before(s,'        static int first,stage;', '''        static double Target(){
            string action=Environment.GetEnvironmentVariable("LAB_TRANSFER_RESIDUAL");
            if(action==null)return .5;
            if(action!="1"||Environment.GetEnvironmentVariable("LAB_REPLAY_DELAY")!="1")
                throw new InvalidOperationException("registered external timing only");
            string metadata=Path.ChangeExtension(Environment.GetEnvironmentVariable("LAB_TAPE"),".phase");
            using(var f=new BinaryReader(File.OpenRead(metadata))){
                if(f.BaseStream.Length!=8)throw new InvalidDataException("one scalar only");
                double x=f.ReadDouble();
                if(!(x>=0&&x<1))throw new InvalidDataException("unusable initial clock");
                return x;
            }
        }
''')
        return replace(s,'double offset=(h*.5-r+h)%h;','double offset=(h*Target()-r+h)%h;')
    rewrite(src/'TitleAlignment.cs',align_control)
    def replay(s):
        s=after(s,'static bool paced;','''
        static readonly bool transition=Environment.GetEnvironmentVariable("LAB_RECORD_BOUNDARY")=="1";
        static int switches;
''')
        s=replace(s,'            Time.captureDeltaTime=delta[Math.Min(tick+1,total-1)];','''            // Issue the same public API call at the same recorded handoff.
            // A zero capture *rate* returns Unity to normal time. It never
            // pauses the simulation, calls physics, or sets a time scale.
            if(transition&&tick==leading){
                Time.captureFramerate=0;
                if(Time.captureFramerate!=0)throw new InvalidOperationException("release");
                switches++;
            }else{
                Time.captureDeltaTime=delta[Math.Min(tick+1,total-1)];
            }''')
        s=replace(s,'late\\twaitTicks\\tfrequency");','late\\twaitTicks\\tfrequency\\tswitches\\tat");')
        return replace(s,'+waitTicks+"\\t"+Stopwatch.Frequency);','+waitTicks+"\\t"+Stopwatch.Frequency+"\\t"+switches+"\\t"+leading);')
    rewrite(src/'TimeTape.cs',replay)
if __name__=='__main__':make(sys.argv[1],edge)
