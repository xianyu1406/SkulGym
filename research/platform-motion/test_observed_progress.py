import unittest
import numpy as np
from observed_progress import classify, motion, reversals, runs, windows, observe, statistics, CONTINUOUS, PAUSED, TASK, PROGRESS


def example(n):
    fields=("room map blocked dialogue scale step_dt globalDt skull second hp damage kills bosses cleared gold bones maxHp "
            "tick requested held pressed footX footY interacting predictions1 predictions0 physics shield policyAction "
            "guardResponses hasDash risk9 taken enemyCount invulnerable").split()
    v={f:np.zeros(n) for f in fields}
    v["tick"]=np.arange(n)
    for k in ("room","map","scale","step_dt","globalDt","skull","physics"):
        v[k][:]=1
    return v


class SustainedMovement(unittest.TestCase):
    def test_excursion_count(self):
        self.assertEqual(reversals([0,.1,-.1,.1,0]),0)
        self.assertEqual(reversals([0,1,0,.1,.2,0,1,2]),2)
        self.assertEqual(reversals([2,1,1,.5,.8,1,1.6,1]),2)
        self.assertEqual(reversals([0,.5,0,.5]),2)

    def test_pauses_and_changes_override(self):
        x=example(6)
        x["room"][:2]=0
        x["dialogue"][2]=1
        x["damage"][3:]=5
        x["gold"][4:]=9
        x["hp"][5]=-1
        self.assertEqual(classify(x).tolist(),[CONTINUOUS,TASK,PAUSED,PROGRESS,CONTINUOUS])

    def test_order_agnostic_pair(self):
        x=example(3)
        x["skull"][1]=0
        x["second"][1:]=1
        self.assertEqual(classify(x).tolist(),[CONTINUOUS,PROGRESS])

    def test_trying_and_returning(self):
        r=np.full(120,2,dtype=np.int32)
        self.assertEqual(motion(np.zeros(121),np.zeros(121),r)["kind"],"trying")
        y=np.r_[np.linspace(0,5,31),np.linspace(5,0,31)[1:],np.linspace(0,5,31)[1:],np.linspace(5,0,31)[1:]]
        self.assertEqual(motion(np.zeros(121),y,r)["kind"],"returning")
        self.assertEqual(motion(np.arange(121),np.zeros(121),r)["kind"],"moving")
        self.assertEqual(motion(np.zeros(121),np.zeros(121),r*0)["kind"],"still")

    def test_all_intervals(self):
        x=example(1002)
        x["blocked"][242:250]=1
        x["taken"][3:]=3
        x["held"][:]=x["requested"][:]=2
        x["interacting"][6]=3
        t=observe(x,np.ones(1002))
        self.assertEqual(t["phases"]["locked"]["n"],9)
        self.assertEqual(t["phases"]["unresolved"]["n"],992)
        self.assertEqual(t["last"]["n"],1)
        y=t["records"]["240"]
        self.assertEqual(len(y["items"]),4)
        self.assertEqual(y["tail"],32)
        p=statistics(y["items"])
        self.assertEqual(p["trying"]["damage"],3)
        self.assertEqual(p["clean"]["windows"],3)

    def test_adjacent_windows(self):
        x=runs(np.array([0,1,1,1,1,0,0,1,1]))
        self.assertEqual(windows(x,2),[(1,3),(3,5),(7,9)])


if __name__=="__main__":
    unittest.main()
