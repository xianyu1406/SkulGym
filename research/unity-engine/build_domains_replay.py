from build_replay import *

def domains(build):
    timing(build)
    src=build/'src'
    shutil.copyfile(here/'support/ReplayDomains.cs.in',src/'TimeTape.cs')
    def adjust(s):
        s=replace(s,'return unscaled+TimeTape.GameSeconds(Time.frameCount-frame);','return unscaled+TimeTape.UnscaledSeconds(Time.frameCount-frame);')
        return replace(s,'return active&&(test||(vanilla&&original));','return active&&((test&&!TimeTape.Lead)||(vanilla&&original));')
    rewrite(src/'SimulationClock.cs',adjust)
if __name__=='__main__':make(sys.argv[1],domains)
