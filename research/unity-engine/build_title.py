"""Measured, bounded time-step experiment in the *private title*, before reset.
All original scene initialization, animation and physics systems still run.
If the title consumes the entire clock budget, revert to its original clock.
"""
from build_warm import *

def title(build):
    isolated_logs(build)
    file=build/'src/LaunchTrace.cs'
    def decorate(s):
        s=after(s,'static bool recording;','''
        static bool pacing;
        static int priorTarget,priorCapture,started;
        static void Restore(){
            if(!pacing)return;
            Time.captureFramerate=priorCapture;Application.targetFrameRate=priorTarget;pacing=false;
        }''')
        s=replace(s,'requested!="passive"&&requested!="capture"','requested!="passive"&&requested!="bounded"&&requested!="limit"')
        s=replace(s,'''            if(requested=="capture"){
                Time.captureFramerate=60;Application.targetFrameRate=-1;
                Mark("fixed-interval");
            }''','')
        s=replace(s,'internal static void Profile(){if(recording)Mark("private-profile");}', '''internal static void Profile(){
            if(!recording)return;
            Mark("private-profile");
            if(requested=="passive"||pacing)return;
            priorTarget=Application.targetFrameRate;priorCapture=Time.captureFramerate;
            started=Time.frameCount;pacing=true;
            if(requested=="bounded"){
                Time.captureFramerate=60;Application.targetFrameRate=-1;
                Mark("fixed-interval");
            }else{
                Application.targetFrameRate=60;
                Mark("bounded-render-loop");
            }
        }''')
        s=after(s,'sum+=Time.deltaTime;raw+=Time.unscaledDeltaTime;', '''
            if(pacing&&requested=="bounded"&&(Time.frameCount-started>=560 || Bench.physics-fixedFirst>=560)){
                Mark("reverted-at-limit");Restore();
            }''')
        return replace(s,'if(requested=="capture")Time.captureFramerate=0;','Restore();')
    rewrite(file,decorate)
if __name__=='__main__':make(sys.argv[1],title)
