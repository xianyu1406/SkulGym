from pathlib import Path
import unittest,tempfile,hashlib
from verify_stage import local,digest,name
class ReleaseTests(unittest.TestCase):
    def test_paths(self):
        with tempfile.TemporaryDirectory()as d:
            root=Path(d).resolve();p=root/'readme.md';p.write_text('example',encoding='utf8')
            self.assertEqual(local(root,'readme.md'),p)
            for s in ('../readme.md','/readme.md','./readme.md','readme.md/','readme.md:second','x//y','a\\b','missing'):
                with self.assertRaises(ValueError):local(root,s)
    def test_bounded(self):
        with tempfile.TemporaryDirectory()as d:
            p=Path(d)/'x';b=b'01234567'*(2**18+1);p.write_bytes(b);records=[]
            self.assertEqual(digest(p,lambda:records.append(True)),hashlib.sha256(b).hexdigest())
            self.assertEqual(len(records),3)
    def test_stop(self):
        def cancel():raise InterruptedError('manual')
        with self.assertRaises(InterruptedError):digest(Path(__file__),cancel)
    def test_label(self):
        self.assertEqual(name('review_01'),'review_01')
        for v in ('A',1,'private/parent','../folder',''):
            with self.assertRaises(ValueError):name(v)
if __name__=='__main__':unittest.main()
