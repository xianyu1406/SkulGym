"""Compare scoped pacing to an instrumented, near-real-time control in the same overlay."""
from build_checked_edges import extend,make,rewrite,replace,before,sys
def observed_only(build):
    extend(build)
    src=build/'src'
    def timing(s):
        return before(s,'            if(!simulation||',r'''            if(!simulation&&Environment.GetEnvironmentVariable("LAB_PACE")=="60"&&
                    Environment.GetEnvironmentVariable("LAB_CLOCK")=="wall"&&mode=="none"&&!keepUnscaled&&!enabled){
                // Control: the original controller and all gameplay clocks read normal wall time.
                // No simulated epoch or carry can be enabled in this process.
                return;
            }
''')
    rewrite(src/'ClockEpoch.cs',timing)
    def watch(s):
        return replace(s,'Environment.GetEnvironmentVariable("LAB_PACE")=="60")','(mode!="observe"&&Environment.GetEnvironmentVariable("LAB_PACE")=="60"))')
    rewrite(src/'TransitionPace.cs',watch)
if __name__=='__main__':make(sys.argv[1],observed_only)
