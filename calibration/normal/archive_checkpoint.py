"""Package a scored, replayed checkpoint. Never writes to older raw runs."""

from basech import *
from proof import judge


def checkpoint(n, i, variant, key):
    record = runs(n)[i]
    audit0 = LOG / "results" / n / "audit.json"
    actual = audit0.with_name(variant + ".json")
    score = read(actual)[i]
    keys = LOG / "recomputed" / n / f"redact-{i}.json"
    replay = read(keys)
    registration = lockfile(n)
    header = read(registration)
    trial = batch(n) / record["file"]
    assert record["id"] == i == score["id"] == replay["trial"]
    assert n == header["name"] == replay["batch"] and replay["policy"] == header["signature"]
    assert replay["entire"] and replay["redacted"] and replay["result"] == record["status"]
    assert sha(trial) == replay["source"] == score["raw"] == record["sha256"]
    assert replay["checked"] == score["frames"] == record["frames"]
    assert not score["warnings"]
    status = judge(score)
    reached = [s["key"] for s in status["stages"] if s["status"] == "passed"]
    assert len(reached) >= 2 and reached[0:2] == ["Chapter1", "Chapter2"]
    if status["victory"]:
        assert len(reached) == 5 and record["status"] == "ending_candidate"
    dest = LOG / "milestones" / key
    dest.mkdir(parents=True, exist_ok=False)
    for file in [
        "archive_checkpoint",
        "audit",
        "proof",
        "reconcile",
        "outledger",
        "invoice",
        "swap_proof",
        "independent",
        "control_replay",
    ]:
        p = BASE / (file + ".py")
        shutil.copy2(p, dest / p.name)
    frozen = manifest(
        [audit0, actual, keys, trial, registration, batch(n) / "session.json", *dest.glob("*.py")]
    )
    zone = next(
        u
        for u in score["records"]
        if u["chapter"] == "Chapter2" and u.get("transformation_release")
    )
    ticket = dict(
        batch=n,
        index=i,
        development=header["kind"] != "chapter-eval",
        initially_seen=score["seed"] in header["prior"],
        original_warnings=read(audit0)[i]["warnings"],
        verification=variant,
        attempts=len(header["plan"]),
        assessment=status,
        entries=score["entries"],
        portal=zone["door"],
        encounter=zone["transformation_release"],
        claim=zone.get("claim"),
        resources=score["life"],
        periodic=[q for q in score["transactions"] if "periodic_barrier" in q],
        run_hash=sha(registration),
        decision_check=replay,
        files=frozen,
        recording=bool(header.get("movie")),
    )
    seal(dest / "evidence.json", ticket)
    print(key, reached, status["reason"], ticket["entries"][-1])


if __name__ == "__main__":
    checkpoint(sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4])
