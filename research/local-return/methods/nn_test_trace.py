"""Synthetic edge cases for the readback pipeline. Not samples from the game."""
from nn_trace import *
import re,unittest,tempfile
class Readback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p=Path(__file__).resolve().parent
        source=(p/'stage9a/src/DecisionStudy.cs').read_text(encoding='utf8')
        cls.cols=''.join(re.findall(r'"([^"]*)"',source.split('const string layout=')[1].split(';')[0])).split()
        assert len(cls.cols)==106
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.d=Path(self.tmp.name)
        n=120;self.n=n
        self.a=np.zeros((n,len(self.cols)),'<f4')
        self.table={k:self.a[:,j]for j,k in enumerate(self.cols)}
        t=self.table
        t['live'][:]=11;t['frame'][:]=np.arange(n);t['scriptFrame'][:]=t['frame']
        t['room'][:]=1;t['ready'][:]=5;t['hp'][:]=100;t['cap'][:]=100
        t['sampled'][1:]=65535;t['sent'][11]=34;t['defensive'][11:13]=1
        t['held'][12]=34;t['action'][12:18]=1;t['ready'][12:18]=32
        t['coast'][14]=1;t['opening'][28:40]=1;t['targetId'][28:40]=-4331
        for i in list(range(28,61))+list(range(87,96)):self.a[:,i]=-1
        t['sent'][30]=64;t['held'][31]=64;t['action'][31:34]=2;t['damage'][45:]=23
        t['usPolicy'][:]=20
    def tearDown(self):self.tmp.cleanup()
    def fixture(self):
        self.a.astype('<f4').tofile(self.d/'rows')
        (self.d/'ledger.bin.gz').write_bytes(gzip.compress((self.d/'rows').read_bytes()))
        self.table['sent'].astype('<i4').tofile(self.d/'actions.bin')
        for name,data in [
           ('planmeta',dict(cell='no-neural',mask=0,frequency=10000000,format=1,width=len(self.cols),columns=' '.join(self.cols))),
           ('latency',dict(frames=self.n,ticks=[0]*5,calls=[0]*5)),
           ('latest',dict(frame=self.n,runTelemetry=[self.n,0,0,0,10,1,1]))]:
            (self.d/(name+'.json')).write_text(json.dumps(data),encoding='utf8')
    def score(self):
        self.fixture();return Ledger(self.d).report()
    def test_exposure(self):
        d=self.score()
        self.assertEqual(d['dash']['executed'],1)
        self.assertEqual(d['dash']['protected'],1);self.assertEqual(d['dash']['stamp_without_key'],1)
        self.assertEqual(d['attack']['attempted'],1)
        self.assertEqual(d['attack']['after24']['dealt'],23.)
        self.assertEqual(d['attack']['windows'],1)
    def test_missing_key(self):
        self.table['held'][12]=0
        d=self.score();self.assertEqual(d['dash']['executed'],0);self.assertEqual(d['press_bit_mismatch'],1)
    def test_incomplete(self):
        self.table['room'][18:]=2
        self.assertEqual(self.score()['dash']['followed'],0)
    def test_no_credit(self):
        self.table['coast'][:]=0;self.table['unmeasured'][16]=1
        self.assertEqual(self.score()['dash']['unclassified'],1)
    def test_impact(self):
        self.table['taken'][19:]=14
        self.assertEqual(self.score()['dash']['paid'],1)
    def test_silent(self):
        self.table['coast'][:]=0
        self.assertEqual(self.score()['dash']['no_visible_need'],1)
    def test_violations(self):
        self.fixture();(self.d/'actions.bin').write_bytes(b'')
        with self.assertRaises(ValueError):Ledger(self.d)
        self.fixture()
        with self.assertRaises(ValueError):Ledger(self.d,'base')
        self.table['nGuard'][6]=1
        with self.assertRaises(ValueError):self.score()
    def test_buttons(self):
        self.table['sent'][32]=32;self.table['held'][33]=32
        d=self.score()
        self.assertEqual(d['dash']['eligible'],1)
    def test_unknown(self):
        self.table['live'][16]=32;d=self.score()
        self.assertEqual(d['dash']['observed'],0)
    def test_zero(self):
        self.table['opening'][:]=0;self.table['ready'][:]=32
        d=self.score();self.assertEqual(d['dash']['eligible'],0);self.assertEqual(d['attack']['windows'],0)
if __name__=='__main__':unittest.main()
