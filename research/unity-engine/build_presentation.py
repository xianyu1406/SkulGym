"""Render-interval experiment; no callbacks or entities removed. Separate native pacing reference."""
from build_domain import *
def display(build):
    managed(build)
    p=build/'src/BenchCore.cs'
    def edit(s):
        s=before(s,'        static int[] tape;', '''        static int renderer,initialRenderer;
        static readonly bool reference=Environment.GetEnvironmentVariable("LAB_NO_CAPTURE")=="1";
''')
        s=after(s,'            if(!play){','''
                // All tape validation still runs, including in the rendering-only experiment.
''')
        s=before(s,'            stream++;', '''            initialRenderer=UnityEngine.Rendering.OnDemandRendering.renderFrameInterval;
            renderer=initialRenderer;
            string interval0=Environment.GetEnvironmentVariable("LAB_RENDER");
            if(!String.IsNullOrEmpty(interval0)){
                renderer=int.Parse(interval0);
                if(renderer!=1&&renderer!=4&&renderer!=16)throw new ArgumentException("render interval");
            }
            if(reference&&(Environment.GetEnvironmentVariable("LAB_PACE")!="60"||Environment.GetEnvironmentVariable("LAB_CLOCK")!="native"||renderer!=1))
                throw new ArgumentException("real-time control requires native clock");
''')
        s=before(s,'LabClock.Frame(tick);','''if(tick==0){
                if(renderer!=initialRenderer)UnityEngine.Rendering.OnDemandRendering.renderFrameInterval=renderer;
                if(reference)Time.captureFramerate=0;
                if(UnityEngine.Rendering.OnDemandRendering.renderFrameInterval!=renderer)throw new Exception("render count readback");
                File.WriteAllText(Path.Combine(root,"entry-clock-"+stream.ToString("D3")+".txt"),
                   Time.captureFramerate+" "+Application.targetFrameRate+" "+initialRenderer+" "+renderer);
            }
            ''')
        s=after(s,'internal static void Release(){','\n            if(initialRenderer>0 && initialRenderer!=renderer)UnityEngine.Rendering.OnDemandRendering.renderFrameInterval=initialRenderer;')
        return s
    rewrite(p,edit)
if __name__=='__main__':make(sys.argv[1],display)
