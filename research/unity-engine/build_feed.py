"""Replace the input source only. Time, game logic, physics and controls stay untouched."""
from build_engine_only import *
from build_probe import before,after
def stream(folder):
    p=folder/'src'
    rewrite(p/'Protocol.cs',lambda s:after(s,'public string token, op;','public string samples; public int sampleFirst=-1;'))
    def attach(s):
        return before(s,'            Wake();\n            remaining=command.frames;',
            '            if(!FrameQueue.Accept(command,episodeFrame)){Reply("Invalid sample sequence");return;}\n')
    rewrite(p/'AgentLink.cs',attach)
    def core(s):
        s=after(s,'LoopProbe.Start(root,stream);','FrameQueue.Open(root,stream);')
        s=before(s,'LoopProbe.End();','FrameQueue.Close();')
        s=replace(s,'if(!play){','if(!play&&!FrameQueue.live){')
        return replace(s,'return play?proposed:tape[i];','return FrameQueue.live?FrameQueue.Read(i):(play?proposed:tape[i]);')
    rewrite(p/'BenchCore.cs',core)
    shutil.copyfile(here/'support/FrameQueue.cs.in',p/'FrameQueue.cs')
def assemble(name):
    d=envroot('SKUL_LAB');v=read(d/'builds/pureclock26/manifest.json')
    folder=build(name,stream,('AgentLink.cs','BenchCore.cs','ClockEpoch.cs','FrameQueue.cs','Protocol.cs'),
                dict(code=sha(Path(__file__)),source=sha(here/'support/FrameQueue.cs.in'),reference=v['dll']))
    new=read(folder/'manifest.json')
    must(sorted(k for k,h in new['sources'].items()if v['sources'].get(k)!=h)==['AgentLink.cs','BenchCore.cs','FrameQueue.cs','Protocol.cs'],'freeze')
if __name__=='__main__':assemble(sys.argv[1])
