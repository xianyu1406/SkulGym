"""Parallel replay for counterfactuals. The policy gets a fresh observable batch every four ticks."""

from world53 import *
from skulgym.mob import take, CODES
from skulgym.volley.policy import rule, resolve


def spawn_class(t, spawn):
    ids = t["ids"]
    x = loc(spawn, ids[0 if t["seed"] == 17 else 1])[0] - spawn["x"]
    return int(x < 3.73) if t["seed"] == 17 else int(x > 12.125)


def start(plan, version, device, backend="warp", ranged=True):
    return setup(
        [room(t, version, ranged, t.get("variant") if version == "spawn" else None) for t in plan],
        device,
        backend,
    )


def cover(frames):
    v = frames[:, 17:].reshape(len(frames), 8, 12)[:, :3, :]
    line = (frames[:, 2:3] - v[:, :, 0] - 67) * v[:, :, 3]
    return (
        (v[:, :, 1] > 0) & (v[:, :, 2] > 0) & (v[:, :, 2] <= 45) & (line >= -600) & (line <= 1700)
    ).all(1)


def opening(bank):
    s, w, slot = bank[:3]
    a = w[:, 8:].reshape(len(s), 8, 16)
    x = np.zeros((len(s), 113), np.int32)
    x[:, 0] = 1
    x[:, 2] = s[:, L.X]
    x[:, 4] = s[:, L.HP]
    x[:, 5] = s[:, L.FACE]
    x[:, 11:13] = slot[:, None]
    x[:, 14] = s[:, L.DCD]
    x[:, 17::12] = a[:, :, 8]
    x[:, 18::12] = a[:, :, 9]
    x[:, 19::12] = a[:, :, 2]
    x[:, 20::12] = a[:, :, 4]
    return x


def scores(t, version, x, v):
    # x[0] is the start. Last row settles the previous input.
    eps = x[1:]
    hp = x[-1, 4]
    ok = x[0, 4] == 100 and np.all(x[0, 18:43:12] > 0)
    deaths = eps[:, 28::12][:, :3].sum(1)
    live = eps[:, 0].astype(bool)
    alive = np.cumsum(deaths) - deaths == 0
    win = bool(ok and deaths.sum() == 3 and hp > 0)
    return dict(
        id=t["id"],
        name=t["name"],
        arm=t["arm"],
        seed=t["seed"],
        rep=t["rep"],
        physics=version,
        valid=int(ok),
        win=int(win),
        clean=int(win and hp == 100),
        loss=int(100 - hp),
        keeper=int(v[:, 5].sum()),
        melee=int(eps[:, 25::12].sum()),
        frames=int(live.sum()),
        three_cover=int((cover(x[:-1]) & alive & live).sum()),
        casts=int(eps[:, 22::12].sum()),
        press=int((eps[:, 6] == 7).sum()),
        keeper_fire=int(v[:, :2].sum()),
        contacts=int(v[:, 3].sum()),
        overflow=int(v[:, 2].sum()),
    )


@torch.no_grad()
def policy(env, actors, models):
    lo, core, guard = models
    act, p, z, x, slot, other = decision(env, lo, core, "all")
    comp = env.observe("urgent")
    urgent = lo(comp[:, :80]).argmax(1)
    active = torch.where(actors < 2, urgent, act)
    y = torch.where((actors < 2)[:, None], comp, x)
    p, z = features(env, y, active)
    guided = correct("rule", guard, p, z, active)
    neural = correct("neural", guard, p, z, active)
    action = torch.where(
        (actors == 1) | (actors == 5), guided, torch.where(actors == 3, neural, active)
    )
    return action


ARMS = ["urgent", "rule", "all", "neural", "masked", "all_rule"]


@torch.no_grad()
def simulate(
    plan,
    models,
    device,
    version="calibrated",
    bank=None,
    backend="warp",
    ranged=True,
    collect=False,
):
    if bank is None:
        bank = start(plan, version, device, backend, ranged)
    env = Volley(bank, device, backend)
    a = torch.tensor([ARMS.index(q["arm"]) for q in plan], device=device)
    horizon = torch.tensor([q["limit"] for q in plan], device=device)
    env.limits.copy_(horizon)
    frames = []
    events = []
    shots = []
    initial = opening(tuple(v.cpu().numpy() for v in bank[:3]))
    for j in range(max(q["limit"] for q in plan) // 4):
        if collect:
            shots.append(env.engine.shots.clone())
        action = policy(env, a, models)
        m = env.advance(action)[-1]
        frames.append(m["log"].clone())
        events.append(m["projectiles"].clone())
        if j % 24 == 23 and env.done.all():
            break
    env.engine.check()
    x = torch.cat(frames, 1).cpu().numpy()
    v = torch.cat(events, 1).cpu().numpy()
    orbs = torch.stack(shots, 1).cpu().numpy() if collect else None
    rows = []
    for i, t in enumerate(plan):
        n = int(x[i, :, 0].sum())
        f = np.vstack([initial[i], x[i, :n]])
        o = v[i, :n]
        r = scores(t, version, f, o)
        rows.append((r, f, o, orbs[i, : (n + 3) // 4] if collect else None))
    return rows


def compare_dev(dest, device):
    plan = read(V52 / "exam/session.json")["trials"]
    old = csvread(OUT / "legacy/episodes.csv")
    metrics = []
    for t in plan:
        state = next(stream(V52 / "exam" / t["file"]))["state"]
        t["variant"] = spawn_class(t, state)
        # Previous masked meant obscuring extra Ent. Evaluate only shared methods.
    plan = [t for t in plan if t["arm"] in ("urgent", "all")]
    model = branch(device)
    for version in ("old", "calibrated", "spawn"):
        b = start(plan, version, device, ranged=False)
        res = simulate(plan, model, device, version, bank=b)
        for t, (r, *_) in zip(plan, res):
            ref = old[t["id"]]
            metrics.append(r | dict(real=int(ref["strict"]), valid_real=int(ref["valid"])))
        for seed in (17, 694):
            rows = [
                q
                for q in metrics
                if q["physics"] == version and q["seed"] == seed and q["valid"] and q["valid_real"]
            ]
            print(
                version,
                seed,
                Counter((r["real"] > 0, r["three_cover"] > 0) for r in rows),
                np.mean([r["three_cover"] for r in rows]),
                flush=True,
            )
    csvout(dest / "development-sim.csv", metrics)


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        compare_dev(OUT, "cuda")
