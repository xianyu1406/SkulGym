import sys, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parent))
from inspect_contacts import load, key_at, contact

class ContactTelemetry(unittest.TestCase):
    def make(self,path,fields,values):
        path.write_text("\t".join(fields)+"\n"+"\t".join(map(str,values))+"\n",encoding='utf8')
        return list(load(path))
    def test_duplicate_known(self):
        with TemporaryDirectory()as root:
            f=Path(root)/'rows.tsv'
            header=['c'+str(i)for i in range(10)]+['left','right','deferred','left','still','unconfirmed','retryCount','cancelLaunch']
            sample=[0]*len(header);sample[10]=1
            line,=self.make(f,header,sample)
            self.assertEqual((line["left"],line["didDepart"]),(1,0))
            sample[-5]=1;sample[10]=0
            line,=self.make(f,header,sample)
            self.assertEqual((line["left"],line["didDepart"]),(0,1))
    def test_duplicate_unknown(self):
        with TemporaryDirectory()as root:
            with self.assertRaises(ValueError):self.make(Path(root)/'x',['x','x'],[2,3])
            with self.assertRaises(ValueError):self.make(Path(root)/'x',['x'],[2,3])
            with self.assertRaises(ValueError):self.make(Path(root)/'x',['x'],['NaN'])
    def test_input(self):
        data=b'\x00\x01\x00\x00'
        self.assertEqual(key_at(data,0),256)
        for i in [-1,1]:
            with self.assertRaises(ValueError):key_at(data,i)
    def test_contacts_require_evidence(self):
        first={'room':1,'head':'a','source':1,'target':2,'to':2,'from':1,'ground':1,'mask':16,
               'movement':1,'version':3,'tick':7,'age':0,'x':0,'y':0,'launch':0,'land':1,
               'facing':1,'roll':1,'nominal':1,'requested':1,'goalX':1,'goalY':1}
        nextrow={**first,'tick':8,'age':1,'ground':0,'mask':0,'sampled':262143,'held':16,'ceiling':0,
                 'inputLock':0,'actorReady':1}
        landed={**nextrow,'tick':9,'age':2,'held':0,'ground':1,'from':2}
        for change,end in [({},'hit'),({'held':2},'unconfirmed'),({'sampled':0},'unconfirmed'),
                           ({'tick':10},'gap'),({'from':1},'returned'),({'from':4},'intermediate'),
                           ({'actorReady':0},'locked'),({'version':4},'transition')]:
            self.assertEqual(contact([first,nextrow,{**landed,**change}],0)['end'],end)
if __name__=='__main__':unittest.main()
