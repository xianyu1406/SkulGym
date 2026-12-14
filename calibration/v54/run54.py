"""Serialized release builder. Execute only after the client has exited."""

from common54 import *
from tables54 import reports
from extra_metrics54 import diagnostic
from viewer54 import render
import torch

if __name__ == "__main__":
    torch.set_num_threads(2)
    out = OUT / "results"
    labels = read(OUT / "panels.json")
    reports(out, labels)
    diagnostic(out)
    from auxiliary54 import edges

    edges(out)
    from audit54 import audit

    audit(out)
    render(out, labels)
