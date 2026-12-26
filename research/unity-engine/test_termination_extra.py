import unittest,tempfile
from pathlib import Path
from engine_run import save,sha
from termination_extra import missing
class Tests(unittest.TestCase):
    def test_no_earlier_game(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp).resolve();folder=root/'work/origin-decisions';folder.mkdir(parents=True)
            (root/'核验').mkdir();(root/'实验').mkdir()
            p=root/'work/origin.json';v=root/'核验/initial.json'
            save(p,dict(jobs=[[x]for x in 'abcd']))
            held=[]
            for k in 'bc':
                save(folder/(k+'.json'),dict(source=sha(p),eligibility='insufficient stable headroom'))
                held.append(dict(tag=k,n=2,reason='insufficient stable headroom'))
            save(v,dict(reports=[dict(n=1,flagged=False)]*2,blocked=held,protocol=sha(p)))
            a,b,c=missing(root,'origin','initial')
            self.assertEqual([x[0]for x in b],[1,2])
            (root/'实验/b').mkdir()
            with self.assertRaises(RuntimeError):missing(root,'origin','initial')
if __name__=='__main__':unittest.main()
