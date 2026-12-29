import struct,tempfile,unittest
from pathlib import Path
from cooldown_receipts import LAYOUT,read_access,reason,crosscheck,timing,MARKS
from threat_stream import BITS


def packet(ready=True,present=True,cooldown=0,tick=0):
    flags=int(present)+int(ready)*2
    return b"SGREADY1"+LAYOUT.pack(tick,flags,-80,-80,cooldown,0,0,0,0,0)+b"\x04Dash"+struct.pack("<ii",-1,1)


class Access(unittest.TestCase):
    def test_read(self):
        with tempfile.TemporaryDirectory()as d:
            p=Path(d)/"ticks"
            for values,tag in [((True,True,0),"ready"),((False,False,0),"no_action"),
                               ((False,True,0),"unavailable_without_positive_wait"),((False,True,.2),"waiting")]:
                p.write_bytes(packet(*values));row,=read_access(p)
                self.assertEqual((reason(row),row["action"]),(tag,"Dash"))
    def test_fail_closed(self):
        with tempfile.TemporaryDirectory()as d:
            p=Path(d)/"ticks"
            for sample in [packet()[:-1],packet()+b"!",packet(tick=7),packet(True,False),packet(cooldown=float("nan"))]:
                p.write_bytes(sample)
                with self.assertRaises(ValueError):list(read_access(p))
    def test_wait_independent_of_swap(self):
        q=[dict(t=i,flags=1,room=1,key=0,held=0)for i in range(12)]
        r=[dict(t=i,flags=5,action="x",dash_cd=.7)for i in range(12)]
        event=dict(t=10,room=1)
        v=timing(event,q,r)
        self.assertTrue(v["waiting_all"]and v["swap"]and not v["ready"])
        r[6]["flags"]|=2
        v=timing(event,q,r)
        self.assertTrue(v["ready"]and not v["waiting_all"])
    def test_cross(self):
        a=dict(t=0,flags=1<<BITS.index("ready"));b=dict(t=0,flags=1<<MARKS.index("ready"))
        crosscheck(a,b);b["flags"]=0
        with self.assertRaises(ValueError):crosscheck(a,b)
if __name__=="__main__":unittest.main()
