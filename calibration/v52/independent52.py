from eval52 import *
from pilot52 import networks, logits, inference


def parity(device):
    net = SetActor().to(device)
    net.load_state_dict(
        torch.load(OUT / "model/selected.pt", map_location=device, weights_only=True)
    )
    lo = baseline(device)
    nets = networks(OUT / "model/selected.npz")
    checks = []
    with torch.no_grad():
        for cap in (1, 2, 3, 4):
            batch = read(CFG / "val.json")[str(cap)]
            env = Mob(batch, n=len(batch), device=device, capacity=cap)
            for i in range(8):
                x = env.observe()
                for masked in (False, True):
                    y = 0.4 * lo(x[:, :80]) + net(x, masked)[0]
                    ref = np.stack(
                        [
                            0.4 * inference(nets["low"], q[:80]) + logits(nets["set"], q, masked)
                            for q in x.cpu().numpy()
                        ]
                    )
                    a = y.cpu().numpy()
                    np.testing.assert_allclose(a, ref, atol=0.00005)
                    assert np.array_equal(ref.argmax(1), a.argmax(1))
                    checks.append(len(a))
                env.advance(y.argmax(1))
    print("numpy parity", sum(checks))


if __name__ == "__main__":
    parity("cuda")
    benchmark("test", "cuda", OUT, True)
