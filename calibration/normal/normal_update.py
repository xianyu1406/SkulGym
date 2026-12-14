"""Internal checkpoint report. Every declared start remains in the table.
No recorded video is required to verify inputs or native game receipts.
"""

from basech import *
from campaign_stats import one
from proof import judge, linked
from html import escape
from collections import Counter

REVISED = {"n10": "audit-handover01", "n11d": "audit-entry01", "n12": "audit-pulse01"}


def item(n):
    a = n.split("=")
    name = a[0]
    return name, a[1] if len(a) > 1 else REVISED.get(name, "audit")


def nfmt(v):
    if v is None:
        return "—"
    if isinstance(v, (int, float)):
        return f"{v:,.2f}".rstrip("0").rstrip(".")
    return str(v)


def stats(label, names):
    dest = LOG / "reviews" / label
    dest.mkdir(exist_ok=False, parents=True)
    stage = []
    attempts = []
    boss = []
    sales = []
    meta = []
    paths = []
    assert len(set(names)) == len(names)
    for spec in names:
        n, key = item(spec)
        p = LOG / "results" / n / (key + ".json")
        canonical = p.with_name("audit.json")
        base = read(canonical)
        audit = read(p)
        reg = read(lockfile(n))
        trials = runs(n)
        group, case, levels, ledger = one(n, key)
        meta.append(
            group | dict(report=key, model=reg.get("options", {}).get("contact"), panel=reg["kind"])
        )
        stage += levels
        sales += ledger
        paths.extend([p, canonical, lockfile(n), batch(n) / "session.json"])
        for trial, record, row in zip(trials, audit, case, strict=True):
            i = trial["id"]
            status = judge(record)
            facts = record.get("entries", [])
            raw = batch(n) / trial["file"]
            if raw.is_file():
                assert sha(raw) == trial["sha256"]
                paths.append(raw)
            eligible = record["label"] != "technical" and not record["warnings"]
            row.update(
                original_warnings=len(base[i]["warnings"]),
                standard=key,
                provisional=not eligible,
                model=reg.get("options", {}).get("contact"),
                third_contact=int(
                    any(x["chapter"] == "Chapter3" and x.get("engaged") for x in facts)
                    and row["passed2"] == 1
                ),
                end_code=status["reason"],
                transport=reg.get("execution", "legacy"),
                receipt=any(q.get("exchanges") for q in trial.get("regions", [])),
            )
            attempts.append(row)
            for z in record.get("records", []):
                named = [
                    q
                    for q in z["actors"]
                    if q["name"] == "AwakenLeiana" or q["name"].startswith("Leiana")
                ]
                if not named:
                    continue
                first = next((q for q in named if q["name"] != "AwakenLeiana" and linked(q)), {})
                awake = next((q for q in named if q["name"] == "AwakenLeiana"), {})
                last = awake.get("killed") if awake and linked(awake) else None
                after = next((x for x in facts if x["chapter"] == "Chapter3"), {})
                boss.append(
                    dict(
                        batch=n,
                        i=i,
                        seed=row["seed"],
                        entry=z["first"],
                        first=first.get("killed"),
                        transformed=awake.get("start"),
                        kill=last,
                        claim=z.get("claim"),
                        choice=(z.get("door") or {}).get("t"),
                        next=after.get("t"),
                        ready=after.get("ready"),
                        strike=(after.get("engaged") or {}).get("t"),
                        certified=row["passed2"],
                        loss=z["damage"],
                        gain=z["heal"],
                        shield=z["shield"],
                        dealt=z["output"],
                        duration=z["last"] - z["first"],
                        outcome=row["status"],
                    )
                )
    for k, rows in (
        ("attempts", attempts),
        ("chapters", stage),
        ("inventory", sales),
        ("two_forms", boss),
    ):
        if rows:
            csvout(dest / (k + ".csv"), rows)
    complete = [v for v in attempts if v["cleared"]]
    counts = Counter(r["status"] for r in attempts)
    unique = {v["seed"] for v in attempts if v["third_contact"]}
    seal(
        dest / "index.json",
        dict(
            attempts=len(attempts),
            status=counts,
            groups=meta,
            identities=sorted(unique),
            normal_victories=complete,
            sources=manifest(
                [*paths, BASE / "campaign_stats.py", BASE / "proof.py", BASE / "normal_update.py"]
            ),
            inputs=names,
        ),
    )
    template = (BASE / "progress_template.html").read_text(encoding="utf8")

    def html(v):
        return escape(nfmt(v))

    def cells(values):
        return "".join("<td>" + html(x) + "</td>" for x in values)

    def tr(data):
        return "<tr>" + cells(data) + "</tr>"

    rows = []
    for a in attempts:
        ident = a["batch"] + "/" + str(a["i"])
        data = [
            a["seed"],
            "已分配" if a["previous"] else "新分配",
            a["model"],
            a["status"],
            a["chapter"],
            a["scene"],
            a["frames"],
            a["lost"],
            a["healed"],
            a["shield"],
            a["final"],
            a["original_warnings"],
            a["issues"],
        ]
        rows.append(
            '<tr data-state="'
            + escape(a["status"])
            + '"><td><a href="../../results/'
            + a["batch"]
            + "/"
            + a["standard"]
            + '.json">'
            + ident
            + "</a></td>"
            + cells(data)
            + "</tr>"
        )
    info = dict(
        date=now(),
        count=len(attempts),
        technical=counts["technical"],
        dead=counts["dead"],
        wins=len(complete),
        reached=len(unique),
        arrivals=sum(v["third_contact"] for v in attempts),
        frames=sum(q["frames"] or 0 for q in attempts),
        hazards=sum(a["issues"] for a in attempts if a["status"] != "technical"),
        timeline="".join(rows),
        sisters="".join(
            tr(
                [
                    z["batch"] + "/" + str(z["i"]),
                    z["first"],
                    z["transformed"],
                    z["kill"],
                    z["claim"],
                    z["choice"],
                    z["next"],
                    z["ready"],
                    z["strike"],
                    z["loss"],
                    z["gain"],
                    z["shield"],
                    z["certified"],
                ]
            )
            for z in boss
        ),
    )
    for k, v in info.items():
        template = template.replace("{{" + k + "}}", v if k in ("timeline", "sisters") else html(v))
    assert "{{" not in template
    (dest / "index.html").write_text(template, encoding="utf8")
    print(label, counts, len(unique), "distinct transfers", len(complete), "complete")


if __name__ == "__main__":
    stats(sys.argv[1], sys.argv[2:])
