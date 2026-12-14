"""Parse *visible* equipment descriptions, never a rarity or item database.
Two matching readings are required. Unparsed conditional effects remain
unscored unless the prior catalog already has a separate estimate for them.
"""

import re
from collections import defaultdict, Counter
from functools import lru_cache
from pathlib import Path
import json
from basech import obj

FAMILIES = {
    "决斗": "duel",
    "智慧": "wisdom",
    "不幸": "misfortune",
    "魔工学": "manatech",
    "放火": "arson",
    "毒杀": "poison",
    "古代之力": "ancient",
    "传家宝": "heirloom",
    "绝对零度": "freeze",
    "战利品": "spoil",
    "宝物": "treasure",
    "突变": "mutant",
    "杰作": "masterpiece",
    "追踪": "chase",
    "飞空": "air",
    "复仇": "revenge",
    "要塞": "fortress",
    "圣物": "relic",
    "老古董": "antique",
    "武具": "arms",
    "魔导工具": "artifact",
    "迅速": "rapidity",
    "暗器": "hidden",
    "强击": "strike",
    "失血过多": "bleed",
    "魔力循环": "mana",
    "处刑": "execute",
}
STAT = {
    "物理攻击力": "physical",
    "魔法攻击力": "magic",
    "攻击速度": "speed",
    "暴击率": "crit",
    "暴击概率": "crit",
    "技能冷却速度": "cooldown",
    "暴击伤害": "critical_damage",
    "移动速度": "move",
}


def _parts(description):
    # Conditional clauses contain qualifiers. Only whole unqualified
    # sentences establish a permanent stat bonus.
    bonuses = {}
    scaled = re.search(r"每(\d+)体力上限，物理攻击力增加(\d+)%。[（(]最多增加(\d+)%", description)
    if scaled:
        hp, pct, limit = map(int, scaled.groups())
        if 1 <= hp <= 100 and 1 <= pct <= 10 and 1 <= limit <= 160:
            bonuses.update(step_hp=hp, per_step=pct, phys_limit=limit)
    for s in re.split(r"[。；\n]+", description):
        clean = "".join(s.split())
        # A separate unchanged-stat clause can appear after a second
        # unconditional percentage. A conditional prefix never qualifies.
        if re.fullmatch(
            r"(?:集中精神速度|攻击速度|暴击率)增加\d+%，(?:物理攻击力|魔法攻击力|暴击率)增加\d+%",
            clean,
        ):
            for claim in clean.split("，"):
                bonuses.update(_parts(claim))
            continue
        pair = re.fullmatch(r"物理攻击力(?:和|及|与)魔法攻击力增加(\d{1,3})%", clean)
        if pair:
            n = int(pair[1])
            if 0 < n <= 200:
                bonuses.update(physical=n, magic=n)
            continue
        hit = re.fullmatch(r"(.{2,8}?)增加(\d{1,3})%", clean)
        if hit and hit[1] in STAT and 0 < int(hit[2]) <= 200:
            bonuses[STAT[hit[1]]] = int(hit[2])
            continue
        hp = re.fullmatch(r"(?:体力上限|最大体力)增加(\d{1,3})", clean)
        if hp and int(hp[1]) <= 125:
            bonuses["vitality"] = int(hp[1])
        guard = re.fullmatch(r"受到的?伤害减少(\d{1,2})%", clean)
        if guard and int(guard[1]) <= 80:
            bonuses["defense"] = int(guard[1])
    return bonuses


def parse(s):
    if not s.get("offerPopup") or s.get("offerTextFault") or s.get("blocked") or s.get("dialogue"):
        return
    active = [
        q
        for q in obj(s)
        if q["active"] and q["interactive"] and q["popup"] and q["category"] == "DroppedGear"
    ]
    if len(active) != 1 or active[0]["name"] != s["offerPopup"]:
        return
    name = active[0]["name"].split("/")
    if len(name) != 3 or not re.fullmatch(r"[a-zA-Z0-9_]{2,70}", name[1]):
        return
    parts = defaultdict(set)
    for field in s.get("offerText") or ():
        tag, _, v = field.partition("|")
        if v:
            parts[tag].add(v.strip())
    if (
        any(len(parts[k]) != 1 for k in ("Name 1", "Name 2", "Text (TMP)"))
        or len(parts["Description"]) > 1
    ):
        return
    if parts["EssenceActiveDesc"]:
        return
    names = tuple(sorted(next(iter(parts[k])) for k in ("Name 1", "Name 2")))
    if not all(re.fullmatch(r"[\u4e00-\u9fff]{2,8}", u) for u in names):
        return
    # Skull popups also have two names. Require at least one identified
    # inscription. This never overrides the separate gate on item interaction.
    if not set(names) & FAMILIES.keys():
        return
    text = next(iter(parts["Description"]), "")
    prices = set()
    for u in parts["Text"]:
        m = re.fullmatch(r"购买\s*[（(]\s*([0-9,]{2,7})\s*[）)]", u)
        if m:
            try:
                val = int(m[1].replace(",", ""))
            except ValueError:
                continue
            if 10 <= val <= 99999:
                prices.add(val)
    key = name[1]
    extra = _parts(text)
    dynamic = "随机" in text and "刻印" in text
    return (
        key,
        dict(
            variable=dynamic,
            groups=[] if dynamic else sorted(FAMILIES[u] for u in names if u in FAMILIES),
            stats=extra,
        ),
        next(iter(prices)) if len(prices) == 1 else None,
    )


@lru_cache(maxsize=3)
def initial(name):
    if not name:
        return {}
    if not re.fullmatch(r"[a-z0-9]+", name):
        raise ValueError(name)
    p = Path(__file__).resolve().parents[2] / ("configs/normal/" + name + ".json")
    return json.loads(p.read_text(encoding="utf8"))["items"]


class Catalogue:
    def __init__(self, name=None):
        self.items = dict(initial(name))
        self.proven = frozenset(self.items)
        self.last = None
        self.uncertain = set()
        self.confirmations = Counter()
        self.from_popup = {}

    def observe(self, s, t):
        row = parse(s)
        if not row:
            return
        key, entry, amount = row
        old = self.last
        self.last = (t, key, entry, amount)
        if not old or old[1] != key or old[2] != entry or not 1 <= t - old[0] <= 12:
            return
        if key in self.items and self.items[key]["groups"] != entry["groups"]:
            self.uncertain.add(key)
        if key in self.uncertain:
            self.items.pop(key, None)
            self.from_popup.pop(key, None)
            return
        self.confirmations[key] += 1
        if key not in self.items or len(entry["stats"]) > len(self.items[key]["stats"]):
            self.items[key] = entry
        if amount and amount == old[3]:
            self.from_popup[key] = dict(at=t, price=amount)

    def group(self, known, name):
        proven = {k for k, v in self.items.items() if name in v["groups"]}
        return (set(known) - self.items.keys()) | proven
