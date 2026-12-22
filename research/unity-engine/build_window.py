"""Bound the simulated title interval by the original count of native physics steps.
No specific title scene or animation is forced. Restoration never calls a new game.
"""
from build_title import *

def window(build):
    title(build)
    f=build/'src/LaunchTrace.cs'
    def decorate(s):
        s=after(s,'static bool pacing;','''
        static int budget=360,activation;
        static bool armed;
        static void Activate(){
            if(!armed)return;
            armed=false;pacing=true;
            priorTarget=Application.targetFrameRate;priorCapture=Time.captureFramerate;
            started=Time.frameCount;
            Time.captureFramerate=60;Application.targetFrameRate=-1;
            Mark("fixed-interval");
        }
        internal static void Prompt(){Mark("prompt");}
''')
        start=s.index('            if(requested=="passive"||pacing)return;')
        end=s.index('        internal static void Sample()',start)
        s=s[:start]+'''            if(requested=="passive"||pacing||armed)return;
            if(requested=="limit"){
                priorTarget=Application.targetFrameRate;priorCapture=Time.captureFramerate;
                started=Time.frameCount;pacing=true;
                Application.targetFrameRate=60;
                Mark("bounded-render-loop");
                return;
            }
            activation=int.Parse(Environment.GetEnvironmentVariable("LAB_BOOT_FIRST")??"0");
            budget=int.Parse(Environment.GetEnvironmentVariable("LAB_BOOT_LAST")??"360");
            if(activation<0||activation>=budget||budget>510)throw new InvalidOperationException("time window");
            armed=true;
            if(activation==0)Activate();
        }
'''+s[end:]
        s=before(s,'            sum+=Time.deltaTime;','            if(armed&&Bench.physics-fixedFirst>=activation)Activate();\n')
        return replace(s,'Time.frameCount-started>=560 || Bench.physics-fixedFirst>=560','Time.frameCount-started>=budget-activation+2 || Bench.physics-fixedFirst>=budget')
    rewrite(f,decorate)
    rewrite(build/'src/AgentLink.cs',lambda s:after(s,'static bool SkipKey(ref IEnumerator __result){','LaunchTrace.Prompt();'))
if __name__=='__main__':make(sys.argv[1],window)
