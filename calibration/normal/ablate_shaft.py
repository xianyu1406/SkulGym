"""Run the previously frozen player in a fresh process with only Hatch
substituted. Stop on the first changed input; no simulation or client.
"""

import sys, importlib.util, hashlib, json, gzip
from pathlib import Path


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main(name, i, tag):
    root = Path(__file__).resolve().parents[2]
    reports = root / "reports-normal"
    spec = json.loads((reports / f"registration/{name}.json").read_bytes())
    folder = reports / "runs" / name
    v = json.loads((folder / "session.json").read_bytes())["trials"][i]
    assert v["status"] == "combat_timeout"
    raw = folder / v["file"]
    assert digest(raw) == v["sha256"]
    src = reports / "versions" / name / "calibration/normal"
    for key, h in spec["files"].items():
        assert digest(root / key) == h
    sys.path.insert(0, str(src))
    from control_replay import hide
    from chapter import Director
    import journey

    assert Path(journey.__file__).resolve().parent == src
    patch = Path(__file__).with_name("shaft.py")
    lib = importlib.util.spec_from_file_location("comparison_hatch", patch)
    mod = importlib.util.module_from_spec(lib)
    lib.loader.exec_module(mod)
    # Only the offline Python replay receives this replacement.
    journey.Hatch = mod.Hatch
    result = None
    with gzip.open(raw, "rb") as f:
        for line in f:
            e = json.loads(line)
            if e["kind"] == "spawn":
                d = Director(hide(e["state"]), {k: v[k] for k in ("panel", "arm", "entry")})
                continue
            if e["kind"] == "decision":
                past = e
                continue
            proposal, key = d.select()
            if key != e["key"]:
                assert proposal.get("committed_drop")
                result = dict(
                    name=name,
                    index=i,
                    pre=d.t,
                    old=e["key"],
                    new=key,
                    first_old=past["nav"],
                    first_new=d.dec["nav"],
                    foot=d.prev["footY"],
                    down_ray=d.prev["rays"][12],
                    grounded=d.prev["grounded"],
                    source=v["sha256"],
                    before=spec["signature"],
                    intervention=digest(patch),
                )
                break
            _, end = d.tick(key, hide(e["state"]))
            assert not end
    assert result
    out = reports / "regression" / tag
    out.mkdir(parents=True, exist_ok=False)
    with (out / "proof.json").open("x") as f:
        json.dump(result, f, indent=1)
    print(result)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), sys.argv[3])
