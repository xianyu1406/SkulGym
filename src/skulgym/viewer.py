"""Optional visual inspector. Training never imports pygame or this module."""

import argparse
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import torch

from . import Rules, SkulGym
from .demo import spar
from .draw import SIZE, Canvas, font, pg
from .replay import FramePlayer, Recorder, Tape

SPEEDS = (0.125, 0.25, 0.5, 1.0, 2.0, 4.0, 8.0)


class Session:
    def __init__(self, n, device, index, seed, config, paused=False, tape=None):
        if tape is not None:
            n = len(tape.initial)
            config = tape.config
        if not 0 <= index < n:
            raise ValueError("--index is zero based and must be smaller than the batch")
        self.index = index
        self.n = n
        self.live = SkulGym(
            n, device, seed=seed, config=replace(config, repeat=1), reuse_buffers=True
        )
        if tape is not None:
            self.live.load_state(
                {"version": 1, "rules": self.live.rule_hash, "state": tape.initial}
            )
        self.rec = Recorder(self.live)
        self.tape = tape
        self.play = FramePlayer(tape, index) if tape is not None else None
        self.paused = paused
        self.boxes = True
        self.manual = False
        self.speed = 3
        self.budget = 0.0
        self.notice = ""
        self.expire = 0.0

    def message(self, text):
        self.notice = text
        self.expire = time.monotonic() + 3

    def tick(self, manual_action=0):
        if self.play is not None:
            self.play.advance()
            if self.play.done:
                self.paused = True
                self.message("回放完毕，终态校验通过。按 R 重播，按 Tab 返回。")
            return
        if len(self.rec.actions) >= 3600:
            self.rec = Recorder(self.live)
            self.message("已开始新录制片段，最多保留 3600 帧。")
        a = spar(self.live)
        if self.manual:
            a[self.index] = manual_action
        self.rec.step(a)

    def current_tape(self):
        if self.play is not None:
            return self.tape
        return self.rec.tape() if self.rec.actions else None

    def key(self, key, manual_action=0):
        if key == pg.K_SPACE:
            if self.play and self.play.done:
                self.play.rewind()
            self.paused = not self.paused
            self.budget = 0
        elif key in (pg.K_PERIOD, pg.K_RIGHT):
            self.paused = True
            self.tick(manual_action)
        elif key in (pg.K_LEFTBRACKET, pg.K_RIGHTBRACKET):
            self.index = (self.index + (1 if key == pg.K_RIGHTBRACKET else -1)) % self.n
            if self.play:
                self.play = FramePlayer(self.tape, self.index)
                self.message("已从所选环境的第一帧开始回放。")
        elif key == pg.K_b:
            self.boxes = not self.boxes
        elif key in (pg.K_EQUALS, pg.K_PLUS, pg.K_KP_PLUS):
            self.speed = min(len(SPEEDS) - 1, self.speed + 1)
        elif key in (pg.K_MINUS, pg.K_KP_MINUS):
            self.speed = max(0, self.speed - 1)
        elif key == pg.K_TAB:
            if self.play:
                self.tape = None
                self.play = None
                self.message("已返回实时训练场。")
            else:
                self.manual = not self.manual
        elif key == pg.K_r:
            self.tape = self.current_tape()
            if self.tape is None:
                self.message("先推进一帧即可回放。")
            else:
                self.play = FramePlayer(self.tape, self.index)
                self.paused = False
                self.budget = 0
                self.message("从片段起点开始回放。")
        elif key == pg.K_s:
            tape = self.current_tape()
            if tape is None:
                self.message("暂无可保存的动作。")
            else:
                path = Path(datetime.now().strftime("arena-%Y%m%d-%H%M%S-%f.npz"))
                tape.save(path)
                self.message(f"已保存全部环境   {path}")

    def paint(self, canvas):
        env = self.play.env if self.play else self.live
        i = 0 if self.play else self.index
        mode = "回放" if self.play else "手动" if self.manual else "自动"
        canvas.paint(
            env.state[i].tolist(),
            env.action_mask[i].tolist(),
            self.index,
            self.n,
            self.paused,
            SPEEDS[self.speed],
            mode,
            self.boxes,
            "REPLAY / CPU" if self.play else f"WARP / {env.device.type.upper()}",
            self.notice if self.expire > time.monotonic() else "",
        )


def key_action(keys, pressed=None):
    d = 1 if keys[pg.K_a] else 2 if keys[pg.K_d] else 0
    for key, offset in (
        (pg.K_LSHIFT, 6),
        (pg.K_RSHIFT, 6),
        (pg.K_w, 3),
        (pg.K_k, 12),
        (pg.K_j, 9),
        (pg.K_l, 15),
    ):
        if pressed == key:
            return d + offset
    return d


def interactive(view):
    pg.display.init()
    pg.display.set_caption("SkulGym   /   Combat lab")
    screen = pg.display.set_mode(SIZE, pg.RESIZABLE)
    surface = pg.Surface(SIZE)
    canvas = Canvas(surface, view.live.config)
    clock = pg.time.Clock()
    pending = None
    while True:
        dt = min(0.1, clock.tick(120) / 1000)
        for event in pg.event.get():
            if event.type == pg.QUIT or (event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE):
                return
            if event.type == pg.KEYDOWN:
                if event.key in (pg.K_LSHIFT, pg.K_RSHIFT, pg.K_w, pg.K_j, pg.K_k, pg.K_l):
                    pending = event.key
                view.key(event.key, key_action(pg.key.get_pressed(), pending))
                if event.key in (pg.K_TAB, pg.K_PERIOD, pg.K_RIGHT, pg.K_r):
                    pending = None
        if not view.paused:
            view.budget += dt * view.live.config.hz * SPEEDS[view.speed]
            while view.budget >= 1 and not view.paused:
                view.tick(key_action(pg.key.get_pressed(), pending))
                pending = None
                view.budget -= 1
        view.paint(canvas)
        if screen.get_size() == SIZE:
            screen.blit(surface, (0, 0))
        else:
            target = surface.get_rect().fit(screen.get_rect())
            screen.fill("#0b1019")
            screen.blit(pg.transform.smoothscale(surface, target.size), target)
        pg.display.flip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--num-envs", type=int, default=256)
    parser.add_argument("--index", type=int, default=0)
    parser.add_argument("--seed", type=int, default=123)
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--paused", action="store_true")
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--record", type=Path)
    parser.add_argument("--frames", type=int, default=0, help="advance before opening")
    parser.add_argument(
        "--screenshot", type=Path, help="render one inspector frame without opening a window"
    )
    args = parser.parse_args()
    if args.frames < 0:
        parser.error("expected non-negative frames")
    tape = Tape.load(args.replay) if args.replay else None
    c = Rules.load(args.config) if args.config else Rules()
    view = Session(args.num_envs, args.device, args.index, args.seed, c, args.paused, tape)
    pg.font.init()
    try:
        for _ in range(args.frames):
            view.tick()
            if view.play and view.play.done:
                break
        if args.screenshot:
            surface = pg.Surface(SIZE)
            view.paint(Canvas(surface, view.live.config))
            pg.image.save(surface, str(args.screenshot))
        else:
            interactive(view)
        if args.record:
            output = view.current_tape()
            if output is None:
                parser.error("recording is empty")
            output.save(args.record)
    finally:
        font.cache_clear()
        pg.quit()


if __name__ == "__main__":
    main()
