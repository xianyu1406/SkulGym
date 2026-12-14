"""Seal the first raw victory and its unchanged controller before a blind roster."""

from basech import *
from frozen import evidence
from witness import corroborate
from independent import Archive
from independent_chapter import unpack


def handover(name, initial=False):
    data = getdata(name)
    meta = read(lockfile(name))
    assert meta["kind"] == "chapter-dev" and len(data["trials"]) == len(meta["plan"])
    verify(meta["files"])
    verify(meta["dependencies"])
    certificate = evidence(name)
    i = int(certificate["id"])
    proof = read(LOG / "results" / name / "steps.json")[i]
    assert proof["full"] and not proof["issues"]
    raw = batch(name) / data["trials"][i]["file"]
    assert sha(raw) == certificate["sample"]
    new = unpack(raw.read_bytes(), data["trials"][i], meta["config"])
    assert json.loads(json.dumps(new)) == proof
    extra = corroborate(Archive(ROOT), name, new)
    audit = {}
    if not initial:
        from impact_view import revised

        checked = revised(Archive(ROOT), name)[i]
        path = LOG / "outgoing" / name / "corrections.json"
        assert path.is_file() and checked["full"] and checked["kill"] and checked["mid_damage"] > 0
        extra["actual_damage"] = checked["phase_damage"]
        audit = dict(changes=sha(path), source=sha(BASE / "outledger.py"))
    if initial:
        folder = LOG / "diagnosis" / name / "first"
        assert proof == read(folder / "provisional.json")
        hold = read(folder / "hold.json")
        verify(hold["files"])
        assert hold["signature"] == meta["signature"] and hold["trace"] == extra["sha"]
        assert hold["source"] == meta["policy_sources"]
    out = LOG / "champions" / name
    out.mkdir(exist_ok=False, parents=True)
    entry = dict(
        version=name,
        opened=meta["time"],
        sealed=now(),
        controller=meta["signature"],
        registry=sha(lockfile(name)),
        candidate=meta["arm"],
        policy=meta["policy_sources"],
        networks=meta["networks"],
        resources=manifest(sorted(p for p in CONF.glob("*") if p.is_file())),
        witness=extra,
        validation=certificate,
        budgets=meta["config"]["budgets"],
        budgets_unchanged=True,
        additional=audit,
        rules="Keep the measured stage-specific ceilings. From an unfiltered fresh stream register exactly ten. All statuses count. At least three complete successes over two distinct observed routes.",
    )
    seal(out / "handover.json", entry)
    print(
        "Reconfirmed",
        name,
        i,
        "from",
        certificate["sample"],
        "through",
        extra["control"],
        flush=True,
    )


if __name__ == "__main__":
    handover(sys.argv[1], "--initial" in sys.argv[2:])
