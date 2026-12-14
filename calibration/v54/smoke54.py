from training54 import *
from skulgym.tactics.arena import Engine


def run():
    torch.set_num_threads(2)
    data = samples(54112, 24, 2)
    banks = [batch(data, d, k) for d, k in [("cpu", "rust"), ("cpu", "warp"), ("cuda", "warp")]]
    envs = [
        Ground(b, device=d, backend=k)
        for b, (d, k) in zip(banks, [("cpu", "rust"), ("cpu", "warp"), ("cuda", "warp")])
    ]
    g = torch.Generator().manual_seed(544)
    for j in range(120):
        a = torch.randint(9, (len(data),), generator=g)
        stats = [e.advance(a.to(e.device))[-1] for e in envs]
        for k in range(1, 3):
            for x, y in zip(envs[0].engine.save(), envs[k].engine.save()):
                torch.testing.assert_close(x, y.cpu())
            torch.testing.assert_close(stats[0]["log"], stats[k]["log"].cpu())
    w = [manual()] * 4
    a = load_actor("cuda")
    r = Runner(len(data) * 4, "cuda", a, banks[2])
    result = r.run(banks[2], w, [0, 1, 2, 3])
    for v in result:
        print(summary(v))
    eager = Runner(len(data) * 4, "cuda", a, banks[2], graph=False)
    np.testing.assert_array_equal(result, eager.run(banks[2], w, [0, 1, 2, 3]))
    print("backend and graph smoke passed")


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        run()
