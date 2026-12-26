"""Private, local Skul process and synchronous JSON transport."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import secrets
import socket
import subprocess
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
GAME = Path(os.environ.get("SKUL_HOME", r"D:\SteamLibrary\steamapps\common\Skul"))
ASSEMBLY = "b279e7a588af06e9b0f06722e851e2117e1eb27619e27a5b8646dc671b5e0eba"


class GameError(RuntimeError):
    """A rejected command or unusable game process."""


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def profile_hashes() -> dict[str, str]:
    folder = Path.home() / "AppData/LocalLow/Southpaw Games/Skul"
    return {p.name: digest(p) for p in folder.glob("*.dat*") if p.is_file()}


def running() -> bool:
    result = subprocess.run(
        ["tasklist.exe", "/FI", "IMAGENAME eq Skul.exe", "/FO", "CSV", "/NH"],
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=True,
    )
    return b'"skul.exe"' in result.stdout.lower()


class Connection:
    def __init__(self, port: int, token: str, timeout: float = 75) -> None:
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=2)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.sock.settimeout(timeout)
        self.reader = self.sock.makefile("rb")
        self.token = token
        self.seq = 0

    def call(self, op: str, **fields: Any) -> dict[str, Any]:
        self.seq += 1
        command = dict(fields, id=self.seq, op=op, token=self.token)
        raw = json.dumps(command, separators=(",", ":"), allow_nan=False).encode()
        if len(raw) >= 4096:
            raise ValueError("Command too long")
        try:
            self.sock.sendall(raw + b"\n")
            line = self.reader.readline(4_194_304)
            if not line.endswith(b"\n"):
                raise ConnectionError("Bridge disconnected or response too large")
            response = json.loads(line)
            if response.get("id") != self.seq:
                raise ConnectionError("Response out of sequence")
        except (OSError, ValueError):
            self.close()
            raise
        if not response["ok"]:
            raise GameError(response["error"])
        return response

    def close(self) -> None:
        self.reader.close()
        self.sock.close()


class Session:
    """Owns one local player, including startup, bridge removal and save checks."""

    def __init__(self, game: Path | str = GAME, *, window: bool = False, logs: Path | None = None):
        self.game = Path(game).resolve()
        self.window = window
        self.logs = logs or (
            ROOT.parent.parent / "work" / "logs"
            if ROOT.parent.name == "outputs"
            else ROOT / ".logs"
        )
        self.process: subprocess.Popen[bytes] | None = None
        self.client: Connection | None = None
        self.bridge = self.game / "BepInEx/plugins/SkulGym.Session.dll"
        self.installed_hash: str | None = None
        self.before: dict[str, str] | None = None
        self.save_unchanged: bool | None = None
        self.status: dict[str, Any] = {}
        self._watcher = None
        self.log = self.logs / f"player-{time.strftime('%Y%m%d-%H%M%S')}.log"

    def start(self) -> Session:
        if self.process is not None:
            return self
        if os.name != "nt":
            raise GameError("The local launcher targets Windows Steam x64")
        if running():
            raise GameError("请先正常退出已经打开的小骨，避免同时操作存档。")
        if digest(self.game / "Skul_Data/Managed/Assembly-CSharp.dll") != ASSEMBLY:
            raise GameError("游戏程序集与已验证版本不同，请先重新适配。")
        for file in (
            "Skul.exe",
            "BepInEx/core/BepInEx.dll",
            "winhttp.dll",
            "2020.3.34/mscorlib.dll",
        ):
            if not (self.game / file).is_file():
                raise GameError(f"Missing game or BepInEx component: {file}")
        self.logs.mkdir(parents=True, exist_ok=True)
        binary = (ROOT / "bin/SkulGym.dll").read_bytes()
        self.before = profile_hashes()
        token = secrets.token_hex(32)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        env = dict(
            os.environ,
            SKULGYM_TOKEN=token,
            SKULGYM_PORT=str(port),
            SteamAppId="1147560",
            SteamGameId="1147560",
        )
        args = [str(self.game / "Skul.exe"), "-logFile", str(self.log)]
        if self.window:
            args += ["-screen-fullscreen", "0", "-screen-width", "960", "-screen-height", "540"]
        else:
            args += ["-batchmode", "-nographics"]
        self.bridge.parent.mkdir(exist_ok=True)
        try:
            from .guard_runtime import configuration, Watch, worker_args
            settings = configuration()
            from .scene_reads import setup as configure_scene_reader
            configure_scene_reader(env, settings[0] if settings else None)
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            if settings:
                args.extend(worker_args(settings[0], self.window))
                flags |= subprocess.BELOW_NORMAL_PRIORITY_CLASS
                self._watcher = Watch(settings, self.game, self.logs, self.before, profile_hashes)
                self._watcher.prepare()
                if running():
                    raise GameError("另一个游戏进程已经启动，保留该进程")
            # A power loss may have left a previous identical, inert copy.
            if not self.bridge.exists() or self.bridge.read_bytes() != binary:
                with self.bridge.open("xb") as file:
                    file.write(binary)
            self.installed_hash = hashlib.sha256(binary).hexdigest()
            if self._watcher:
                self._watcher.recheck()
            self.process = subprocess.Popen(
                args,
                cwd=self.game,
                env=env,
                creationflags=flags,
            )
            if self._watcher:
                self._watcher.attach(self.process)
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                if self._watcher:
                    self._watcher.check()
                if self.process.poll() is not None:
                    raise GameError(f"Skul exited during startup, see {self.log}")
                if self.client is None:
                    try:
                        self.client = Connection(port, token)
                    except OSError:
                        time.sleep(0.15)
                        continue
                self.status = self.client.call("status")
                if self.status["ready"] and self.status["isolated"]:
                    return self
                time.sleep(0.2)
            raise GameError(f"Timed out waiting for isolated bridge, see {self.log}")
        except BaseException:
            self.close()
            raise

    def call(self, op: str, **kwargs: Any) -> dict[str, Any]:
        if self.client is None:
            raise GameError("Session not started")
        if self._watcher:
            self._watcher.check()
        response = self.client.call(op, **kwargs)
        if self._watcher:
            self._watcher.check()
        return response

    def close(self) -> None:
        watcher, self._watcher = self._watcher, None
        try:
            self._close_owned(watcher is not None)
        finally:
            if watcher:
                watcher.close()

    def _close_owned(self, guarded: bool) -> None:
        if self.process:
            if self.client:
                if self.process.poll() is None:
                    with contextlib.suppress(OSError, ValueError, GameError):
                        if guarded:
                            self.client.sock.settimeout(6)
                        self.client.call("quit")
                self.client.close()
                self.client = None
            try:
                self.process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                self.process.wait(timeout=10)
            self.process = None
        if self.installed_hash is not None:
            if self.bridge.exists() and digest(self.bridge) == self.installed_hash:
                self.bridge.unlink()
            self.installed_hash = None
        if self.before is not None:
            self.save_unchanged = self.before == profile_hashes()
            self.before = None
            if not self.save_unchanged:
                raise GameError("检测到正式存档指纹变化，已停止。请先检查 Steam 云同步。")

    def __enter__(self) -> Session:
        return self.start()

    def __exit__(self, *exc: object) -> None:
        self.close()
