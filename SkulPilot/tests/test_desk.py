"""Create withdrawn Tk widgets only. Never start a game, send clicks or read desktop state."""
from pathlib import Path
import sys,unittest,tempfile,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import tkinter as tk
from types import SimpleNamespace
from desktop import App
from campaign_desk import CampaignDesk,ONE,MANY,NO_LEVEL,DEVICE,INVEST,POLICIES,newest,describe,command
from test_mission import save
from pilot.mission import Goal,plan,World
from dataclasses import asdict

class Files(unittest.TestCase):
    def test_validated_source(self):
        with tempfile.TemporaryDirectory()as tmp:
            p=Path(tmp)
            self.assertIsNone(newest(p))
            d=p/'campaigns/run';d.mkdir(parents=True)
            (d/'latest.dat').write_bytes(b'unread fixture')
            self.assertIsNone(newest(p))
            (d/'report.json').write_text('{"runs":[{"verified":true}]}')
            self.assertEqual(newest(p),d/'latest.dat')
            args=command('inspect',p/'目标 记录.json',newest(p),2,True)
            self.assertIn('--inspect',args);self.assertIn(str(newest(p)),args)
            self.assertNotIn('--blank',args)
            self.assertIn('--blank',command('x',p/'x.json',None,1))
            self.assertNotIn('--runtime',command('x',p/'x.json',None,1))
            self.assertEqual(command('x',p/'x.json',None,1,False,'single')[-2:],['--runtime','single'])
            with self.assertRaises(ValueError):command('x',p/'x.json',None,1,True,'unknown')
            with self.assertRaises(ValueError):command('x',p/'x.json',None,-1)
    def test_text(self):
        x=save(2,True,continued=True,activeFlags=3,witch=[0]*12)
        dec=plan(World.observe(x),Goal(clear=10))
        out=describe(x,dec.dump(),{},None)
        self.assertIn('未完对局',out);self.assertIn('继续未完对局',out);self.assertIn('科技 2 项',out)
class Form(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root=cls.root=tk.Tk();root.withdraw()
        cls.app=App(root)
    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()
    def setUp(self):
        self.d=CampaignDesk(self.app,show=False);self.app.native_desk=self.d
    def tearDown(self):self.d.close()
    def test_layout(self):
        d=self.d
        for k in d.tabs:
            d.select(k);self.root.update_idletasks()
            box=d.tabs[k][1]
            self.assertGreater(box.winfo_reqwidth(),200)
            print(k,'requested',box.winfo_reqwidth(),box.winfo_reqheight(),'overall',d.window.winfo_reqwidth(),d.window.winfo_reqheight())
            self.assertLess(d.window.winfo_reqwidth(),1080)
        self.assertFalse(self.root.winfo_ismapped());self.assertFalse(d.window.winfo_ismapped())
    def test_goal(self):
        d=self.d
        g,src,n=d.parameters();self.assertIsNone(src);self.assertEqual(g.clear,10);self.assertEqual(n,0)
        d.scope.set(ONE);d.goal.set('普通模式');d.dark.set(True);d.update_scope()
        with self.assertRaises(ValueError):d.parameters()
        d.goal.set('魔镜 6');d.king.set(True);d.invest.set(INVEST[2]);d.device.set(DEVICE[3]);d.enable[0].set(True)
        g,src,n=d.parameters()
        self.assertEqual(n,1);self.assertEqual((g.challenge,g.dark,g.emperor),(6,6,True))
        self.assertEqual(g.witch_cap,(0,)*12);self.assertEqual(g.devices,('SkullManufacturingMachine',))
        self.assertEqual(g,Goal.parse(json.loads(json.dumps(asdict(g)))))
        d.scope.set(MANY);d.king.set(False);d.dark.set(False);d.goal.set(NO_LEVEL)
        with self.assertRaises(ValueError):d.parameters()
        d.shop.set(POLICIES['collect']);d.limit.set('2')
        self.assertEqual(d.parameters()[2],2)
    def test_bundles(self):
        d=self.d
        self.assertEqual(len(d.gear.get_children()),52)
        for head,items in d.groups.items():
            d.gear.selection_set(head);d.mark('目标')
            self.assertEqual(set(d.parameters()[0].targets),set(items))
            d.mark('排除');d.shop.set(POLICIES['collect'])
            self.assertEqual(set(d.parameters()[0].exclude),set(items))
            d.mark('自由')
    def test_source(self):
        d=self.d;d.blank.set(False);d.source_change()
        with self.assertRaises(ValueError):d.parameters()
        with tempfile.TemporaryDirectory()as tmp:
            src=Path(tmp).resolve()/'用户 测试.dat'
            src.write_bytes(b'not parsed by the panel')
            d.source.set(str(src));self.assertEqual(d.parameters()[1],src)
            self.assertEqual(src.read_bytes(),b'not parsed by the panel')
            d.blank.set(True);d.source_change();self.assertIsNone(d.parameters()[1])
if __name__=='__main__':unittest.main()
