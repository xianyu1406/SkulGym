from profile_io import native_digest,files,reference
from pathlib import Path
from tempfile import TemporaryDirectory
import os,unittest,hashlib
class DirectoryVerification(unittest.TestCase):
    def test_changes(self):
        with TemporaryDirectory()as temp:
            h=Path(temp)
            names=['entry.dat','a.data','b.DAT.tmp','档案.dat.old','AData.bin','data','a.dat.tmp.dat','.dot.dat']
            for i,name in enumerate(names):
                f=h/name;f.write_bytes(bytes([i])*((i*30003)%400000))
                self.assertEqual(native_digest(f),hashlib.sha256(f.read_bytes()).hexdigest())
                self.assertEqual(reference(h),files(h))
            (h/'folder.dat').mkdir()
            before=files(h);p=h/'档案.dat.old'
            m=p.stat();bytes0=p.read_bytes()
            p.write_bytes(bytes([20])*len(bytes0));os.utime(p,ns=(m.st_atime_ns,m.st_mtime_ns))
            self.assertNotEqual(files(h),before)
            self.assertEqual(reference(h),files(h))
            p.unlink();self.assertEqual(reference(h),files(h))
            self.assertNotIn(p.name,files(h))
    def test_empty(self):
        with TemporaryDirectory()as t:
            self.assertEqual({},files(t))
            with self.assertRaises(FileNotFoundError):files(Path(t)/'no_directory')
if __name__=='__main__':unittest.main()
