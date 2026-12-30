"""Reuse the exact bounded scene and frame decoder. The original released-plan reader stays unchanged."""
from pathlib import Path
import sys
import hashlib


def derive(destination):
    origin=Path(__file__).resolve().parent/"CheckReleasedRoute.cs"
    if (not destination.is_dir() or destination.resolve()!=destination
            or destination==origin.parent.parent or origin.parent.parent in destination.parents):
        raise ValueError("use an independent folder")
    s=origin.read_text("utf8")
    if hashlib.sha256(s.encode()).hexdigest()!="94f7ccd004ff42787d091f78cf9a03a69b834809f65e7e919f1c06c635a72d91":
        raise ValueError("unexpected motion reader")
    head=s[:s.index("    static void Travel(")]
    check="internal static class CheckReleasedRoute"
    if head.count(check)!=1:
        raise ValueError("unexpected anchor")
    head=head.replace(check,"internal static partial class AirProbe")
    # Keep only the current age's jump capacity alongside the measured air usage.
    head=head.replace("internal int sent;","internal int sent,remaining;")
    head=head.replace("new State{pose=p,sent=sent,scene=layout}","new State{pose=p,sent=sent,scene=layout,remaining=available}")
    p=destination/"AirFrames.cs"
    payload=(head+"}\n").encode()
    if p.exists():
        if p.read_bytes()!=payload:
            raise ValueError("reader already differs")
    else:
        with p.open("xb")as h:h.write(payload)


if __name__=="__main__":
    derive(Path(sys.argv[1]))
