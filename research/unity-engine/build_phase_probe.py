"""Passive high-precision frame/physics clock alignment observer."""
from build_domains_replay import *
def clocks(build):
    domains(build)
    def watch(s):
        s=replace(s,'randomD globalDt";','randomD globalDt engineSeconds physicalSeconds unscaledSeconds requestedInterval";')
        return after(s,'row[80]=Chronometer.global.deltaTime;', '''
            row[81]=Time.timeAsDouble;
            row[82]=Time.fixedTimeAsDouble;
            row[83]=Time.unscaledTimeAsDouble;
            row[84]=Time.captureDeltaTime;''')
    rewrite(build/'src/BenchCore.cs',watch)
if __name__=='__main__':make(sys.argv[1],clocks)
