"""One serialized post-experiment process. Never run during a live session."""

from proof53 import *


def run():
    torch.set_num_threads(2)
    archive()
    out = OUT / "results"
    report(out, selections())
    compact_replay("cpu", out)
    from qualify53 import analyze

    analyze(out)
    render(out)


if __name__ == "__main__":
    run()
