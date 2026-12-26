from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from delivery_audit import account
from input_rollup import diagnose
from streaming_delivery import read_trace,np,save
from streaming_aggregate import fold
from burst_review import sensitivity

class EvidenceStream(TestCase):
    def case(self,root,native=True,alter=False):
        folder=root/'slot01';slot=folder/'e000';slot.mkdir(parents=True)
        keys='tick mask held sampled bind unity unityNext pressed released readerr'
        if native:keys+=' inputClear inputBefore inputLast inputSeen inputEnabled inputDuplicate inputTime'
        f=folder/'meter-000.f64';layout=f.with_suffix('.layout')
        layout.write_text(keys+'\n1000\nTest\nNull\nauto\n',encoding='utf8')
        save(slot/'entry.json',dict(held=0));save(slot/'result.json',dict(frames=7))
        values=[0,2,2,0,16,16,0];last=0;rows=[]
        for i,m in enumerate(values):
            clear=(1<<18)-1 if i==3 else 0
            old=0 if clear else last;u=200+i
            row=[i,m,m,262143,u,u,u+1,m&~old,old&~m,0]
            if native:row.extend([clear,old,old,262143,262143,0,u])
            rows.append(row);last=m
        if alter:rows[5][2]=0;rows[4][5]=1234
        np.array(rows,dtype='<f8').tofile(f);np.array(values,dtype='<i4').tofile(folder/'actions.bin')
        return f
    def test_identical_at_arbitrary_chunk_boundaries(self):
        for native in [True,False]:
            for alter in [True,False]:
                with TemporaryDirectory()as d:
                    f=self.case(Path(d),native,alter)
                    for width in [1,3,5,100]:
                        x,y,z=read_trace(f,width=width)
                        self.assertEqual(x,account(f))
                        self.assertEqual(y,diagnose(f,7))
                        self.assertEqual(len(z['meter']),64)
    def test_invalid_span(self):
        with TemporaryDirectory()as d:
            f=self.case(Path(d))
            with f.open('ab')as h:h.write(b'!')
            with self.assertRaises(RuntimeError):read_trace(f)
    def test_complete_incomplete_and_unobserved(self):
        with TemporaryDirectory()as d:
            f=self.case(Path(d));r,h,v=read_trace(f)
            items={'slot01/file':dict(basic=r,history=h,seal=v)}
            z=fold([dict(tag='a',frames=7,status='completed'),dict(tag='b',frames=0,status='incomplete'),dict(tag='c',frames=20,status='native',mode='auto')],
                lambda name,row:items if name!='c'else{})
            self.assertEqual(z['totals']['partial'],7)
            self.assertEqual(z['totals']['metered'],14)
            self.assertEqual(z['totals']['unobserved'],20)
    def test_diagnostic_margin_does_not_issue_calls(self):
        rows=[dict(rules=[2048,6144,4352,12288,1536],request=1,reasons={'1':[]},tag='test',snapshot=dict(available=6891))]
        self.assertEqual(sensitivity(rows,{'test'},0)['would_start'],1)
        self.assertEqual(sensitivity(rows,{'test'},512)['would_start'],0)
