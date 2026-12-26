import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from profile_io import ReadEveryByte,reference
from observer_variant.guard_cost import Measured

class Copy:
    def __init__(self,p):self.p=p
    def profile_hashes(self):return reference(self.p)

class FileProtection(unittest.TestCase):
    def test_match_every_request(self):
        with tempfile.TemporaryDirectory()as folder:
            p=Path(folder)/'AppData/LocalLow/Southpaw Games/Skul';p.mkdir(parents=True)
            file=p/'example.dat';file.write_bytes(b'123456')
            old=reference(p)
            with patch('pathlib.Path.home',return_value=Path(folder)):
                a=ReadEveryByte(Copy(p),old);b=Measured(Copy(p),old)
                for i in range(260):self.assertEqual(a.profile_hashes(),b.profile_hashes())
                self.assertEqual(a.finish()['requests'],260)
                self.assertEqual(b.finish()['requests'],260)
                file.write_bytes(b'123455')
                with self.assertRaises(RuntimeError):a.profile_hashes()
                with self.assertRaises(RuntimeError):b.profile_hashes()
                file.write_bytes(b'123456')
                with self.assertRaises(RuntimeError):a.profile_hashes()
                with self.assertRaises(RuntimeError):b.finish()
if __name__=='__main__':unittest.main()
