"""Assemble previously isolated variants. Never let one alternative check the other."""
from build_collector import *
from build_guarded import attach_guard

def candidate(build):
    collection(build)
    attach_guard(build)
    src=build/'src'
    def validate(s):
        return after(s,'internal static void Prepare(){','''
            if(SceneIndex.on&&((Environment.GetEnvironmentVariable("LAB_QUERY")??"off")!="off"))
                throw new InvalidOperationException("two query paths cannot serve as each other's oracle");
            if(SceneIndex.on&&!SceneIndex.guarded&&!SceneIndex.shadow)
                throw new InvalidOperationException("unchecked index builds are not a combined candidate");
            if(Environment.GetEnvironmentVariable("LAB_RENDER")!=null && Environment.GetEnvironmentVariable("LAB_RENDER")!="1")
                throw new InvalidOperationException("renderer callback fidelity");''')
    rewrite(src/'BenchCore.cs',validate)
if __name__=='__main__':make(sys.argv[1],candidate)
