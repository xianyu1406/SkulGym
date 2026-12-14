"""Quarantine a sole experiment-owned orphan after an external host loss.
Run from the isolated interpreter. Never start a process or change a trial.
"""

from livech import *
import ctypes, subprocess


def recover(name):
    with exclusive():
        assert __debug__
        meta = getdata(name, False)
        spec = read(lockfile(name))
        last = meta["launches"][-1]
        assert meta["lock"] == sha(lockfile(name)) and meta["phase"] == spec["name"] == name
        assert not meta.get("finished") and meta["isolated"] and last["isolated"]
        assert meta["trials"][-1]["status"] == "active" and not last.get("finished")
        assert spec["execution"] == "headless" and not spec["movie"]
        verify(spec["files"])
        for pid in (last["client"], last["host"]):
            r = ctypes.windll.kernel32.OpenProcess(0x101000, False, pid)
            if r:
                try:
                    if ctypes.windll.kernel32.WaitForSingleObject(r, 0) != 0:
                        raise ValueError("Earlier owner still present, leave it alone")
                finally:
                    ctypes.windll.kernel32.CloseHandle(r)
            else:
                assert ctypes.windll.kernel32.GetLastError() == 87
        session = Local(window=False, logs=WORK / "client-logs" / name)
        path = session.bridge
        assert not running() and path.is_file() and not path.is_symlink()
        assert path.name == "SkulGym.Session.dll" and path.resolve() == path.absolute()
        assert path.parent.name == "plugins" and path.parent.parent.name == "BepInEx"
        assert sha(path) == meta["plugin"] == spec["observer"]
        stamp = hashlib.sha256(json.dumps(profile_hashes(), sort_keys=True).encode()).hexdigest()
        assert meta["fingerprint"] == stamp == read(WORK / "protected.json")["stamp"]
        folder = LOG / "interruptions" / name / str(last["first"])
        folder.mkdir(exist_ok=False, parents=True)
        assert folder.resolve().is_relative_to(LOG.resolve()) and folder.drive == path.drive
        raw = batch(name) / meta["trials"][-1]["file"]
        seal(folder / "before.json", meta)
        seal(
            folder / "check.json",
            dict(
                time=now(),
                fingerprint=stamp,
                plugin=sha(path),
                raw=sha(raw) if raw.exists() else None,
                processes_gone=True,
            ),
        )
        assert not running() and sha(path) == meta["plugin"]
        path.rename(folder / "archived-plugin.bin")
        assert sha(folder / "archived-plugin.bin") == meta["plugin"] and not path.exists()
        print("Isolated orphan archived, original saves verified", name)


if __name__ == "__main__":
    recover(sys.argv[1])
