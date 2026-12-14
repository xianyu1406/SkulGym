"""Read-only check after an evaluation exits. Never starts a Session or alters a save."""

from basech import *


def final_check(name, tag):
    from capture56 import Session, profile_hashes, running

    report = getdata(name)
    expected = read(WORK / "protected.json")
    connection = Session(logs=WORK / "client-logs" / name)
    live = profile_hashes()
    digest = hashlib.sha256(json.dumps(live, sort_keys=True).encode()).hexdigest()
    status = dict(
        when=now(),
        latest=name,
        session=sha(batch(name) / "session.json"),
        profile_files=len(live),
        all_hashes_match=digest == report["fingerprint"] == expected["stamp"],
        checked_count=len(live) == expected["n"],
        bridge_absent=not connection.bridge.exists(),
        game_exited=not running(),
        recorded_sandbox=bool(report["isolated"]),
        released=all(
            report.get(k) for k in ("removed", "matched", "save_unchanged", "game_exited")
        ),
    )
    print(typed(status), flush=True)
    top = LOG / "closures"
    top.mkdir(exist_ok=True)
    seal(top / f"{tag}.json", status)
    assert all(
        status[k]
        for k in (
            "all_hashes_match",
            "checked_count",
            "bridge_absent",
            "game_exited",
            "recorded_sandbox",
            "released",
        )
    )


if __name__ == "__main__":
    final_check(*sys.argv[1:])
