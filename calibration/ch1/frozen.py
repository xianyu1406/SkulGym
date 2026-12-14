"""Source closure and frame allocation for chapter transfer."""

from basech import *
import ast


def source_dependencies(folder):
    """Follow project-local imports. Shared ancestors are in the baseline SHA manifest."""
    pool = {p.stem: p for p in folder.glob("*.py")}
    queue = ["chapter", "livech", "journey", "independent_chapter"]
    used = {}
    while queue:
        k = queue.pop()
        if k in used:
            continue
        f = pool[k]
        used[k] = sha(f)
        astree = ast.parse(f.read_text("utf8"))
        for node in ast.walk(astree):
            names = []
            if isinstance(node, ast.ImportFrom) and node.module:
                names.append(node.module.split(".")[0])
            if isinstance(node, ast.Import):
                names.extend(s.name.split(".")[0] for s in node.names)
            queue.extend(name for name in names if name in pool and name not in used)
    return dict(sorted(used.items()))


def model_identity(folder):
    return {p.name: sha(p) for p in sorted(folder.glob("*.npz"))}


def collect_durations(proof):
    # Durations are from the first uninterrupted victory. Keep all originally
    # measured windows, including any NPC and multi-stage transition.
    table = defaultdict(list)
    for q in proof["rooms"]:
        if q["chapter"] != "Chapter1":
            continue
        typ = (
            "boss"
            if q["boss"]
            else "mid"
            if q["mid"]
            else "combat"
            if q["active"]
            else "shop"
            if q["shop"] or set(q.get("visible", ())) & {"AbilityBuffDisplay", "CollectorReroll"}
            else "entrance"
            if q["stage"] == 0 and q["path"] == 0
            else "special"
        )
        table[typ].append(
            dict(
                start=q["start"],
                end=q["end"],
                elapsed=q["end"] - q["start"],
                to_gate=None if q["last_input"] is None else q["last_input"] - q["start"],
            )
        )
    tran = [q["entry"] - q["frame"] for q in proof["gateproof"] if q["frame"] is not None]
    return dict(
        rooms=dict(table),
        total=proof["frames"],
        transition=tran,
        final_response=proof["response"] - proof["chapter_change"],
    )


def evidence(name):
    folder = LOG / "results" / name
    meta = read(lockfile(name))
    old = LOG / "versions" / name
    db = getdata(name)
    assert db["entry"] == "entry" and meta["entry"] == "entry" and not meta["skip_story"]
    assert meta["kind"] == "chapter-dev"
    assert source_dependencies(BASE) == source_dependencies(old / "calibration/ch1")
    assert model_identity(CONF) == model_identity(old / "configs/ch1")
    proof = next(r for r in read(folder / "steps.json") if r["full"])
    trial = db["trials"][int(proof["id"])]
    assert (
        trial["status"] == "second_control"
        and trial["seed"] == proof["seed"]
        and trial["diagnostic_stop"] == ""
    )
    assert sha(batch(name) / trial["file"]) == trial["sha256"]
    timings = collect_durations(proof)
    d = read(CONF / "chapter.json")["budgets"]
    for portal in proof["gateproof"]:
        if portal.get("frame") is not None:
            cap = (
                d.get("chapter_transition", 3600)
                if portal["entry"] == proof["chapter_change"]
                else d["transition"]
            )
            assert portal["entry"] - portal["frame"] <= cap
    assert timings["total"] <= d["full"]
    for k, x in timings["rooms"].items():
        assert all(z["to_gate"] is None or z["to_gate"] < d[k] for z in x)
    return dict(
        measured=timings,
        id=proof["id"],
        sample=trial["sha256"],
        verdict=sha(folder / "chapter-proof.json"),
        sealed=meta["signature"],
    )


def draw(count, rng):
    seen = existing()
    # Log every collision rather than rejecting unplayed openings.
    state = rng.getstate()
    requested = []
    result = []
    excluded = []
    while len(result) < count:
        value = rng.randrange(10_000_000, 1_999_999_999)
        requested.append(value)
        if value in seen or value in result:
            excluded.append(value)
        else:
            result.append(value)
    return result, dict(
        initial=state,
        all_draws=requested,
        repeated=excluded,
        prior=sorted(seen),
        kind="one random stream, no map lookup",
    )
