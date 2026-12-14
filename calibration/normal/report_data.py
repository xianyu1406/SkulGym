"""Published cohort snapshots built from registered complete attempts.
A version-specific warning always remains visible even when a second audit
later accounts for the event. No recalculation promotes a failed trial.
"""

from basech import *
from campaign_stats import one
from collections import defaultdict


def artifact(p):
    return p.relative_to(LOG).as_posix() if p.exists() else None


def episode_files(n, i, packs):
    movie = LOG / "movies" / n / f"{i:04d}.mp4"
    meta = movie.with_name(movie.stem + "-validation.json")
    verified = False
    if meta.exists() and movie.exists():
        ev = read(meta)
        verified = not ev["flags"] and ev["frame_log"]["sha256"] == sha(movie)
    return dict(
        geometry=packs.get((n, i)),
        recording=artifact(movie),
        player=artifact(movie.with_suffix(".html")),
        video_verified=verified,
        check=artifact(meta),
        policy_check=artifact(LOG / "recomputed" / n / ("redact-" + str(i) + ".json")),
        raw=artifact(batch(n) / f"{i:04d}.jsonl.gz"),
        award=artifact(movie.with_name(movie.stem + "-chapter2.json")),
    )


def snapshot(names):
    prior_chapter = read(ROOT / "reports-ch1/runs/final02/session.json")
    cases = {q["seed"]: q for q in prior_chapter["trials"] if q["status"] == "combat_timeout"}
    history = defaultdict(list)
    for k, q in cases.items():
        for z in q["regions"]:
            if z["map"].startswith("08("):
                history[k].append(
                    dict(
                        batch="final02",
                        i=q["id"],
                        room=z["room"],
                        frames=z["duration"],
                        end=z["last"]["hp"],
                        out=False,
                    )
                )
    groups = []
    rows = []
    packs = {}
    for p in sorted((LOG / "replay").glob("*.json")):
        for j, row in enumerate(read(p).get("runs", ())):
            packs[row["batch"], row["index"]] = artifact(p.with_suffix(".html")) + "#run=" + str(j)
    for name in names:
        reg = read(lockfile(name))
        if reg.get("sample") == "framing":
            continue
        batch_stats, attempts, levels, prices = one(name)
        group = batch_stats | dict(
            description=reg["reason"],
            sample=reg["sample"],
            mode=reg["kind"],
            control=reg["options"].get("contact"),
            recording=bool(reg.get("movie")),
            registration=artifact(lockfile(name)),
            session=artifact(batch(name) / "session.json"),
            metrics=artifact(LOG / "results" / name / "audit.json"),
            later=sorted(artifact(p) for p in (LOG / "results" / name).glob("audit-*.json")),
        )
        groups.append(group)
        data = runs(name)
        for v in attempts:
            i = v["i"]
            offer = episode_files(name, i, packs)
            r = data[i]
            if v["seed"] in cases:
                found = []
                for z in r.get("regions", []):
                    if z["chapter"] == "Chapter1" and z["map"].startswith("08("):
                        found.append(
                            dict(
                                batch=name,
                                i=i,
                                room=z["room"],
                                frames=z["duration"],
                                end=z["last"]["hp"],
                                out=bool(z["exit"] and z != r["regions"][-1]),
                            )
                        )
                history[v["seed"]].extend(
                    found or [dict(batch=name, i=i, room=None, frames=None, end=None, out=False)]
                )
            ending = r.get("regions", [])[-1] if r.get("regions") else None
            loss = r.get("loss", 0)
            restored = r.get("heal", 0)
            action = Counter()
            combat = []
            for q in r.get("regions", []):
                action.update(q["actions"])
                if q["boss"] or q["mid"] or any(x.startswith("Leiana") for x in q["actor_types"]):
                    combat.append(
                        dict(
                            chapter=q["chapter"],
                            index=q["room"],
                            kind="mid" if q["mid"] else "boss",
                            start=q["start"],
                            end=q["end"],
                            hp=q["entry"]["hp"],
                            last=q["last"]["hp"] if q != ending else r["hp"],
                            loss=q["loss"],
                            heal=q["heal"],
                            shield=q["shield"],
                            kills=len(q["killed"]),
                            zero=q["zero"],
                            out=bool(q["exit"] and q != ending),
                        )
                    )
            ledger = [u for u in prices if u["i"] == i]
            rows.append(
                v
                | dict(
                    files=offer,
                    stages=[u for u in levels if u["i"] == i],
                    combat=combat,
                    elapsed=r.get("frames"),
                    remaining=(ending.get("last") or {}).get("items", []) if ending else [],
                    counts=action,
                    spent=sum(u["spent"] for u in ledger),
                    purchases=sum(u["spent"] > 0 for u in ledger),
                    debits=ledger,
                )
            )
    model = read(LOG / "cast/castfit01/frozen.json")
    return dict(
        at=now(),
        groups=groups,
        runs=rows,
        hard={str(k): v for k, v in history.items()},
        candidate=dict(
            best=model["best"],
            calibration=read(LOG / "cast/castfit01/results.json"),
            mirror=read(LOG / "cast/cast01-parity.json"),
        ),
        evidence=dict(
            chronicle=artifact(LOG / "DEVELOPMENT.md"),
            video=artifact(LOG / "movies/camera01/0000.html"),
            orbit=artifact(LOG / "orbs/orbs01/summary.json"),
            market=artifact(LOG / "market/sweep01/summary.json"),
        ),
    )


def build(label, stages):
    data = snapshot(stages)
    p = LOG / ("研究进度-" + label + ".html")
    out = LOG / "reviews" / label
    out.mkdir(exist_ok=False, parents=True)
    seal(out / "snapshot.json", data)
    source = (BASE / "report_shell.html").read_text(encoding="utf8")
    assert source.count("/* CAMPAIGN */") == 1
    content = source.replace("/* CAMPAIGN */", typed(data).replace("<", "\\u003c"))
    with p.open("x", encoding="utf8", newline="\n") as f:
        f.write(content)
    print(p, len(data["runs"]), sha(p))


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2:])
