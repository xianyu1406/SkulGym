import torch

from skulgym import Rules
from skulgym import layout as L
from skulgym.draw import SIZE, Canvas, font, pg
from skulgym.replay import Tape
from skulgym.viewer import Session, interactive


def test_session_and_render(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    pg.font.init()
    v = Session(17, "cpu", 4, 78, Rules())
    v.key(pg.K_SPACE)
    assert v.paused
    v.key(pg.K_TAB)
    v.key(pg.K_PERIOD, 5)
    assert v.live.state[4, L.Y] > 0 and v.live.state[4, L.T] == 1
    v.key(pg.K_RIGHTBRACKET)
    assert v.index == 5
    v.key(pg.K_EQUALS)
    assert v.speed == 4
    v.key(pg.K_MINUS)
    v.key(pg.K_b)
    assert not v.boxes and v.speed == 3
    v.key(pg.K_TAB)
    for _ in range(111):
        v.tick()
    final = v.live.state.clone()
    v.key(pg.K_s)
    tape = Tape.load(next(tmp_path.glob("*.npz")))
    assert torch.equal(tape.final, final)
    v.key(pg.K_r)
    assert not v.paused
    surface = pg.Surface(SIZE)
    canvas = Canvas(surface, v.live.config)
    for _ in range(112):
        v.tick()
        if v.play.frames % 13 == 0:
            v.paint(canvas)
    assert v.play.done and v.paused
    assert torch.equal(v.play.env.state[0], final[5])
    assert torch.equal(v.live.state, final)
    v.key(pg.K_LEFTBRACKET)
    assert v.play.frames == 0 and v.index == 4
    v.key(pg.K_TAB)
    assert v.play is None
    font.cache_clear()
    pg.quit()


def test_sdl_event_loop(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    pg.font.init()
    pg.display.init()
    v = Session(8, "cpu", 0, 123, Rules(), paused=True)
    for key in (pg.K_PERIOD, pg.K_RIGHTBRACKET, pg.K_b):
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=key))
    pg.time.set_timer(pg.QUIT, 140, loops=1)
    try:
        interactive(v)
        assert v.live.state[0, L.T] == 1 and v.index == 1 and not v.boxes
    finally:
        font.cache_clear()
        pg.quit()
