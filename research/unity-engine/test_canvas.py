from unittest import TestCase
from tempfile import TemporaryDirectory
from canvas_probe import emit,amounts,settings,SITES,KEY,Path

class CanvasMarkers(TestCase):
    def test_code_uses_read_only_callbacks(self):
        s=emit()
        self.assertNotIn('__TOTAL__',s)
        self.assertEqual(s.count('Bind(h,'),len(SITES))
        for n in range(len(SITES)):
            self.assertIn(f'static void Begin{n}(',s)
            self.assertIn(f'static void End{n}(',s)
        self.assertNotIn('__result',s)
        self.assertNotIn('SetActive(',s)
        self.assertEqual({k for k,v in settings(True).items()if settings(False)[k]!=v},{'LAB_CANVAS_AUDIT'})
    def test_nested_budget(self):
        labels=['method','stage','windows','depth','errors','calls','inclusive','own','frequency','sampled','noCullFlag','canCullTransparent','alphaZero']
        with TemporaryDirectory()as d:
            f=Path(d)/'temp.tsv'
            data=['\t'.join(labels)]
            for a,k,_,_ in SITES:
                data.append('\t'.join([a+'.'+k,*map(str,[3,120,0,0,100,100,12,1000,1,1,1,0])]))
            f.write_text('\n'.join(data),encoding='utf8')
            m={'readings':{KEY:{'total_s':1.,'calls':120}}}
            self.assertEqual(amounts(f,m,1000)['problems'],[])
            m['readings'][KEY]['total_s']=.001
            self.assertIn('coverage',amounts(f,m,1000)['problems'])
            m['readings'][KEY]['calls']=119
            self.assertGreater(len(amounts(f,m,1000)['problems']),1)
