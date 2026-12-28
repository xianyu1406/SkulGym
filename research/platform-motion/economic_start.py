"""Audit initial economic differences before comparing same-source controls.

Compare priced stock and actual debits rather than assuming a repeated seed
implies the same shop. No state is injected or modified.
"""
from __future__ import annotations

import collections
import gzip
import json
import math
import struct


def validate(state):
    keys = ("stock", "currency", "prices", "objectIds", "objectNames")
    n = len(state["stock"])
    if any(len(state[k]) != n for k in keys) or state.get("priceFault"):
        raise ValueError("unverified offers")
    if any(not math.isfinite(v) or v<0 for v in state["prices"]):
        raise ValueError("invalid price")
    return n


def offers(state):
    n = validate(state)
    rows = collections.defaultdict(list)
    for i in range(n):
        kind = state["stock"][i]
        if not kind or not state["currency"][i]:
            continue
        key = kind, state["currency"][i], state["objectNames"][i]
        rows[key].append(state["prices"][i])
    return rows


def price_pair(left, right):
    if left["seed"] != right["seed"]:
        raise ValueError("different seed")
    a, b = offers(left), offers(right)
    compared, unpaired = [], []
    for k in sorted(set(a)|set(b)):
        if len(a[k]) == len(b[k]) == 1:
            compared.append(dict(stock=k[0], unit=k[1], seller=k[2],
                   left=a[k][0], right=b[k][0], delta=b[k][0]-a[k][0]))
        else:
            unpaired.append(dict(key=list(k), left=sorted(a[k]), right=sorted(b[k])))
    return dict(compared=compared, unpaired=unpaired, changes=sum(v["delta"]!=0 for v in compared),
                left=sum(len(x) for x in a.values()), right=sum(len(x)for x in b.values()))


def transaction(before, after, action):
    if (after["frame"] != before["frame"]+1 or after["room"] != before["room"] or
        not action & 2048 or after["sampled"]!=262143 or after["held"]!=action
        or not before["interacting"] or before.get("sensorError") or after.get("sensorError")):
        return None
    n = validate(before)
    matching = [i for i in range(n) if before["objectIds"][i]==before["interacting"]]
    if len(matching)!=1:
        return None
    k, = matching
    stock = before["stock"][k]
    split = stock.split("|")
    price = before["prices"][k]
    if (not stock or len(split)<2 or split[0]!="Item" or not split[1] or price<=0 or
            before["currency"][k] != "Gold" or before["gold"]-after["gold"] != price):
        return None
    gained = collections.Counter(after["items"]) - collections.Counter(before["items"])
    if gained != {split[1]:1}:
        return None
    return dict(t=before["frame"], stock=stock, paid=price, start=before["gold"], end=after["gold"])


def sample(folder):
    entry = json.loads((folder/"entry.json").read_bytes())
    raw = (folder/"actions.bin").read_bytes()
    actions = [k for k, in struct.iter_unpack("<I",raw)]
    with gzip.open(folder/"states.jsonl.gz","rb") as f:
        states = {}
        previous = -1
        for state in map(json.loads,f):
            t = state["frame"]
            if not previous < t < len(actions):
                raise ValueError("state clock")
            states[t] = state
            previous = t
    if 0 not in states or entry["frame"]!=0:
        raise ValueError("missing first state")
    if offers(entry) != offers(states[0]):
        raise ValueError("entry and first control disagree")
    transactions = []
    for t,row in states.items():
        if t+1 in states and actions[t] & 2048 and row["interacting"]:
            deal = transaction(row, states[t+1], actions[t])
            if deal:
                transactions.append(deal)
    return entry, actions, states, transactions


def prefix(left, right):
    if (left.parent/"opening.dat").read_bytes() != (right.parent/"opening.dat").read_bytes():
        raise ValueError("different starting file")
    a,ka,sa,pa=sample(left)
    b,kb,sb,pb=sample(right)
    n=min(len(ka),len(kb))
    stop=next((i for i in range(n)if ka[i]!=kb[i]),n)
    fields=("room","map","blocked","dialogue","skull","nextSkull","gold","hp","taken","kills",
            "damage","items","objectNames","prices","stock","enemyCount","x","y")
    clocks=sorted(set(sa)&set(sb))
    first = {}
    for name in fields:
        first[name]=next((i for i in clocks if sa[i].get(name)!=sb[i].get(name)),None)
    return dict(seed=a["seed"],first_state_difference=first,
        same_prefix=stop,first_keys=[ka[stop],kb[stop]] if stop<n else None,common_samples=sum(t<=stop for t in clocks),
        initial=price_pair(a,b),before_difference=[[p for p in deals if p["t"]<stop] for deals in (pa,pb)],
        later_transactions=[[p for p in deals if p["t"]>=stop] for deals in (pa,pb)],
        scope="First jointly sampled differences only. Actual input history is continuous. No causal attribution.")
