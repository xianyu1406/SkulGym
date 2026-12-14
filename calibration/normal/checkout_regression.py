"""One real failed transaction. Check modal priority, on-screen identity and
same-avatar HP reconciliation. The historical score and outcome stay sealed."""

from basech import *
from independent import button
from exchange import PendingSwap, next_move
from swap_proof import indicated
from chapter import cmd
import cap_receipt
from copy import deepcopy


def study(n, i, output):
    v = runs(n, False)[i]
    p = batch(n) / v["file"]
    assert v["status"] == "dead" and sha(p) == v["sha256"]
    last = None
    receipt = None
    evidence = []
    labels = []
    start = None
    cap_event = None
    nav = None
    with gzip.open(p, "rb") as f:
        for l in f:
            if l.startswith(b'{"kind":"decision"'):
                d = json.loads(l)
                if d.get("valuation", {}).get("remove") and d["code"] == 98:
                    nav = d["valuation"]
                    start = d["t"]
                continue
            if not l.startswith(b'{"kind":"frame"'):
                continue
            if not nav:
                continue
            e = json.loads(l)
            s = e["state"]
            t = s["frame"]
            if s.get("menuFocus") and "/ItemSelectPopup/" in s["menuFocus"]:
                old = indicated(s)
                action, predicted = next_move(s, nav)
                if old and predicted:
                    assert old == predicted
                    labels.append(dict(t=t, selected=old, proposal=action))
                    ui = s
            if button(e["key"]) in (4096, 8192) and s["pressed"] & button(e["key"]):
                evidence.append(
                    dict(t=t, key=e["key"], owner=d["task"], action=d["nav"], locked=s["blocked"])
                )
            if last and last["items"] != s["items"]:
                plus = list((Counter(s["items"]) - Counter(last["items"])).elements())
                minus = list((Counter(last["items"]) - Counter(s["items"])).elements())
                receipt = dict(t=t, removed=minus, added=plus, paid=last["gold"] - s["gold"])
            if receipt and t == receipt["t"] + 1:
                data = deepcopy(e)
                amt = cap_receipt.split(last, s, data, t, receipt["t"])
                cap_event = dict(
                    t=t,
                    loss=e["loss"],
                    in_game_damage=s["taken"] - last["taken"],
                    decrement=amt,
                    before=[last["hp"], last["maxHp"]],
                    after=[s["hp"], s["maxHp"]],
                )
                contaminated = deepcopy(e)
                assert (
                    cap_receipt.split(
                        last, s | dict(taken=s["taken"] + 1), contaminated, t, receipt["t"]
                    )
                    == 0
                )
                assert cap_receipt.split(last, s, deepcopy(e), t, None) == 0
                assert amt > 0 and amt == e["loss"] and not data["loss"]
                break
            last = s
    assert receipt and labels and labels[-1]["selected"] == receipt["removed"][0] != nav["remove"]
    assert labels[0]["proposal"] in (10001, 10002, 10004, 10008)
    assert evidence[-1]["key"] == 14096 and evidence[-2]["key"] == 18192 and evidence[-2]["locked"]
    assert receipt["added"] == [nav["item"]]
    unknown = ui | dict(menuReadFailure=True)
    m = PendingSwap()
    m.active = dict(
        start=start, plan=nav, inventory=ui["items"], gold=ui["gold"], n=0, ack=None, no_signal=21
    )
    now = ui["frame"]
    assert m.control(unknown, now, cmd)["code"] == 18192
    for t in range(now + 2, now + 80, 2):
        assert m.control(unknown, t, cmd)["code"] in (0, 18192)
    assert (
        m.control(
            unknown | dict(blocked=False, dialogue=False, menuGraphics=[], menuFocus=""),
            now + 80,
            cmd,
        )["code"]
        == 0
    )
    assert m.abort is None
    data = dict(
        batch=n,
        index=i,
        original=v["sha256"],
        offer=start,
        goal=nav,
        actions=evidence,
        ui=labels,
        confirmed=receipt,
        capacity=cap_event,
        original_hp_decrement=v["loss"],
        damage_excluding_sole_capacity_debit=v["loss"] - cap_event["decrement"],
        historical_status=v["status"],
        evaluation="wrong item removed after a cancellation request; do not grant success",
        version=manifest(
            [
                BASE / f
                for f in (
                    "exchange.py",
                    "swap_proof.py",
                    "chapter.py",
                    "cap_receipt.py",
                    "checkout_regression.py",
                )
            ]
        ),
    )
    out = LOG / "regression" / output
    out.mkdir(exist_ok=False, parents=True)
    seal(out / "transaction.json", data)
    print(data["actions"], receipt, cap_event, labels[0])


if __name__ == "__main__":
    study(sys.argv[1], int(sys.argv[2]), sys.argv[3])
