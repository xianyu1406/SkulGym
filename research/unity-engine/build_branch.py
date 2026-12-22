"""Gate an alternative suffix on a verified fresh prefix. Never claim an OS clone."""
from build_domain import *
def gate(build):
    managed(build);p=build/'src'
    def attach(s):
        s=before(s,'        static readonly bool verbose=', '''        static int checkpoint;
        static string chunk;
        static long pending;
        internal static void Fence(int frame){
            if(checkpoint!=frame||frame<=0)return;
            if(output==null||raw==null||!rng||!native||mode!="witness")throw new InvalidOperationException("missing prefix observation");
            output.Flush();raw.Dispose();raw=null;
            object state=UnityEngine.Random.state;
            var words=new double[4];
            for(int i=0;i<4;i++)words[i]=Convert.ToDouble(randomFields[i].GetValue(state));
            string basis=Path.Combine(root,chunk);
            File.WriteAllLines(basis+".fence",new string[]{frame.ToString(),Time.frameCount.ToString(),physics.ToString(),
                String.Join(",",Array.ConvertAll(words,x=>x.ToString(System.Globalization.CultureInfo.InvariantCulture)))});
            pending=Stopwatch.GetTimestamp();
            raw=new StreamWriter(new GZipStream(File.Open(basis+".suffix.jsonl.gz",FileMode.CreateNew),CompressionMode.Compress),new UTF8Encoding(false),65536);
        }
''')
        s=after(s,'string file="meter-"+stream.ToString("D3");', '''
            chunk=file;pending=0;
            checkpoint=int.Parse(Environment.GetEnvironmentVariable("LAB_CUT")??"0");
            if(checkpoint<=0||checkpoint>=tape.Length)throw new ArgumentException("branch point");''')
        return after(s,'if(tick==0)LoopProbe.Arm();','''
            if(tick==checkpoint){
                if(pending==0||Stopwatch.GetTimestamp()-pending>Stopwatch.Frequency*12)throw new InvalidOperationException("stale release");
                pending=0;
            }''')
    rewrite(p/'BenchCore.cs',attach)
    rewrite(p/'AgentLink.cs',lambda s:before(s,'                Pilot.Flush();','                Bench.Fence(episodeFrame);\n'))
    rewrite(p/'CommandWait.cs',lambda s:replace(s,'? 1500 : 200','? 15000 : 200'))
if __name__=='__main__':make(sys.argv[1],gate)
