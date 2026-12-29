from pathlib import Path
import struct
import tempfile
import unittest
from threat_stream import FOOTER,HEADER,ROW,LABELS,BITS,DANGER,BOX,FOE,SHOT,stream,bits,receipts,match


def make(*,rows=1,bad=False,terms=0,mask=2):
    raw=HEADER.pack(b"SGTHRT01",1000000)
    for tick in range(rows):
        x={k:0 for k in LABELS}
        x.update(t=tick,room=1,unity=tick+100,sampled=262143,key=mask,
          flags=sum(1<<BITS.index(k)for k in ("ground","collected","valid","box_channel","projectile_channel")),request=-1,since_dash=-1,
          width=.25,height=1,hp=50,maximum=100,sequence=1,base=1,legacy=.5,p9=.2,policy=.5 if bad else .26,
          boxes=1,foes=1,shots=1,risks=1,source=-8)
        raw+=ROW.pack(*(x[k]for k in LABELS))+FOE.pack(-8,*([0]*17))+SHOT.pack(7,*([0]*8))
        raw+=BOX.pack(-11,1,3,2,4,3,0,0,1)+DANGER.pack(1,0,0,0,.5,.5,3,1,0,1,2,0,14)
        raw+=struct.pack("<q",71)
    return raw+struct.pack("<i",-1)+FOOTER.pack(rows+terms,0,0,71*rows)


class Recorder(unittest.TestCase):
    def test_wire(self):
        with tempfile.TemporaryDirectory()as t:
            f=Path(t)/"raw";f.write_bytes(make(rows=2));check={}
            a,b=stream(f,check)
            self.assertEqual((a["t"],b["t"],a["box"][0][0],a["shot"][0][0]),(0,1,-11,7))
            self.assertTrue(bits(b,"collected"));self.assertEqual(check["n"],2)
            self.assertFalse(bits(a,"evading"))
    def test_bad(self):
        with tempfile.TemporaryDirectory()as t:
            f=Path(t)/"raw"
            for sample in (make()[:-1],make()+b"x",make(bad=True),make(terms=1),make(mask=-1),b"BAD"):
                f.write_bytes(sample)
                with self.assertRaises(ValueError):list(stream(f,{}))
    def test_match(self):
        with tempfile.TemporaryDirectory()as t:
            f=Path(t)/"raw";f.write_bytes(make())
            item,=stream(f,{})
            base=dict(t=0,body=dict(x=0,y=0,width=.25,height=1),geometry=dict(room=1),risks=[])
            with self.assertRaises(ValueError):match(base,item)
            from threat_stream import RISK_FIELDS
            base["risks"]=[dict(zip(RISK_FIELDS,item["risk"][0],strict=True))]
            match(base,item)
            base["risks"][0]["start"]=1
            with self.assertRaises(ValueError):match(base,item)
    def test_clock(self):
        with tempfile.TemporaryDirectory()as t:
            f=Path(t)/"receipts.tsv"
            s="number\twhen\tlast\treading\towner\tprojectile\tamount\tresult\n1\t423\t0\t0\t8\t7\t2.5\t0\n"
            f.write_text(s,encoding="utf8")
            self.assertEqual(receipts(f)[0]["amount"],2.5)
            f.write_text(s+"2\t420\t1\t0\t8\t7\t0\t1\n",encoding="utf8")
            with self.assertRaises(ValueError):receipts(f)
if __name__=="__main__":unittest.main()
