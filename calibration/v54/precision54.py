"""Locate first discrete differences on independent examples. No action overrides."""

from heldout54 import *
from skulgym.tactics.arena import opponents


@torch.no_grad()
def compare():
    data = read(CFG / "independent.json")
    selected = [268, 203, 141]
    specs = trials()
    out = []
    for dev in ["cpu", "cuda"]:
        e = Ground(batch([data[i] for i in selected], dev), device=dev, horizon=720)
        net = load_actor(dev)
        theta = torch.tensor(np.array([specs[5][1], specs[11][1], manual()]), device=dev)
        mode = torch.tensor([0, 0, 1], device=dev)
        first = torch.tensor([-1, -1, 1], device=dev)
        ticks = []
        for i in range(116):
            obs, player, v = opponents(e)
            u = score(
                obs,
                player,
                (e.columns == e.engine.slots[:, None]) & (e.age[:, None] > 0),
                theta,
                torch,
            )[0]
            act, sw, slot = policy(e, theta, mode, net, first)
            x = e.observe("urgent")[:, :80]
            logits = net(x)
            ticks.append(
                [
                    a.clone().cpu().numpy()
                    for a in (act, sw, slot, logits, obs, u, x, e.engine.s, e.engine.w)
                ]
            )
            e.advance(act)
        out.append(ticks)
    for j, key in enumerate(selected):
        for i, (a, b) in enumerate(zip(*out)):
            diff = [k for k in (0, 1, 2, 7, 8) if not np.array_equal(a[k][j], b[k][j])]
            if diff:
                print("first diff", key, "frame", i * 4, "indices", diff)
                for t in (a, b):
                    print(
                        "action switch slot",
                        t[0][j],
                        t[1][j],
                        t[2][j],
                        "logits",
                        t[3][j],
                        "dx",
                        t[4][j, :, 0],
                        "utility",
                        t[5][j],
                    )
                print(
                    "obsdiff",
                    [
                        (k, float(a[6][j, k]), float(b[6][j, k]))
                        for k in np.where(a[6][j] != b[6][j])[0]
                    ][:11],
                )
                break
        else:
            print("no deviation", key)


if __name__ == "__main__":
    torch.set_num_threads(2)
    compare()
