"""Produce offline-only variants from a pinned motion-model revision.

Never overwrite a source in the player project. Generated files live in a
separate directory; repeat extraction requires identical results.
"""
import hashlib
from pathlib import Path
import sys

SOURCE = Path(__file__).resolve().parent.parent / "src"


def transform(name, expected, edits):
    text = (SOURCE / name).read_text(encoding="utf-8")
    if hashlib.sha256(text.encode()).hexdigest() != expected:
        raise ValueError("unexpected source revision")
    for needle, value in edits:
        if text.count(needle) != 1:
            raise ValueError("ambiguous injection")
        text = text.replace(needle, value)
    return text


def save(path, text):
    if path.exists():
        if path.read_text(encoding="utf-8") != text:
            raise ValueError("cannot change an existing generated program")
        return
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write(text)


def derive(dest):
    if not dest.is_dir() or dest.resolve() == SOURCE or dest.is_relative_to(SOURCE):
        raise ValueError("independent destination required")
    motor = transform("MotionWorld.cs", "cb5f70a8c138bc6d95bf7da3a2895f4f91dead87116320975b1a23c02bc8f525", [
        ("Dynamics d,int mask,float xScale=1){", "Dynamics d,int mask,float xScale=1,int atLaunch=0){"),
        ("a.dashSide=a.facing;a.boosted=true;", "a.dashSide=atLaunch==0?a.facing:atLaunch;a.boosted=true;"),
    ])
    planner = transform("JointHorizon.cs", "d7fbe3b95f8733daa1104189129ccbeac19439b8097494d5e05955b92f6cb564", [
        ("internal sealed class JointHorizon {", """internal sealed class JointHorizon {
        internal int heldSide, launches, changes;"""),
        ("world.Step(ref b,s.dynamics,mask,scale);", """int heading=t==1?heldSide:0;
                    world.Step(ref b,s.dynamics,mask,scale,heading);
                    if(t==1&&b.boosted){
                        launches++;
                        if(b.dashSide!=s.body.facing)changes++;
                    }"""),
    ])
    save(dest / "WorldObservation.cs", motor)
    save(dest / "HorizonObservation.cs", planner)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise ValueError("output directory expected")
    derive(Path(sys.argv[1]).resolve())
