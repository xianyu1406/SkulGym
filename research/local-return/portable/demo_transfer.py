"""Two invented target-like scenarios. Values are examples, not real game measurements."""
from transfer_core import State, Action, Scenario, rank, Window, moving_box, protect
from fieldkit import Event, reconcile, FailureMemory, shortest_path


def choose(goals, bonus):
    data = State("demo/save-copy", 9, {"coins": 12, "access": 0, "health": 4},
                 frozenset(goals), frozenset(), frozenset({"preserve", "tool", "market", "unsafe"}))
    choices = [
        Action("preserve", {}, {}, 0),
        Action("tool", {"coins": 5}, {"access": 1}, 0, seconds=2),
        Action("market", {"coins": 8}, {}, 6, seconds=3),
        Action("unsafe", {"health": 4}, {}, 99),
    ]
    next_choices = [
        Scenario(3, (Action("reach", {"access": 1}, {}, 3, completes=frozenset({"archive"})),
                     Action("trade", {"coins": 7}, {}, 4))),
        Scenario(1, (Action("exit", {}, {}, 2),)),
    ]
    return rank(data, choices, next_choices, reserve={"health": 1}, per_second=.15, per_loss=2,
                goal_bonus=bonus, discount=.90)


def run():
    fast = choose([], {})
    collect = choose(["archive"], {"archive": 12})
    assert fast[0].key=="market" and collect[0].key=="tool"
    assert fast[-1].why=="reserve" and collect[-1].why=="reserve"
    print("同一存档，目标改变时的选择", fast[0].key, collect[0].key)
    for item in collect:
        print(" ",item.key,item.why,item.now,item.future,item.score)
    # Raw movement and its delayed follow-up are represented in the same units.
    hit = moving_box((-4.5,0),(1,0),(.5,.5),12,4)
    burst = moving_box((0,7.5),(0,-1),(.5,.5),12,7)
    assert (hit,burst)==(Window(4,5,4),Window(7,8,7))
    first=protect([hit],range(9),span=4,startup=1,opportunity=2)
    joint=protect([hit,burst],range(9),span=4,startup=1,opportunity=2)
    assert first==(0,2) and joint==(3,9)
    print("单段与双段预测的防御起点",first[0],joint[0])
    path={"A":[("B",1),("C",2)],"B":[("D",1)],"C":[("D",1)],"D":[]}
    memory=FailureMemory("permanent")
    before=shortest_path(path,"A","D",memory.blocked(0))
    memory.fail("B","D",1)
    after=shortest_path(path,"A","D",memory.blocked(2))
    assert before.path==("A","B","D")and after.path==("A","C","D")
    print("同一地图确认有向连接不可用后",before.path,after.path)
    log=[Event(1,"request","r01","hero","coins",-5,12)]
    assert not reconcile(12,12,log).accepted
    assert reconcile(12,7,log+[Event(2,"post","r01","hero","coins",-5,7)]).accepted
    print("只有请求时未确认，收到匹配扣款后确认")
if __name__=="__main__":run()
