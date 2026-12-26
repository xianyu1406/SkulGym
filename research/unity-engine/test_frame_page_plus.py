import unittest,json
from pathlib import Path
from frame_page_plus import generate
from test_frame_page import Scope
from native_capacity_export import reconstruct

class InternetFreePage(unittest.TestCase):
    def test_both_windows(self):
        html,sources=generate()
        page=Scope();page.feed(html);page.close()
        self.assertEqual(page.tags,[])
        self.assertFalse(page.links)
        self.assertEqual(page.elements['table'],6)
        self.assertEqual(page.elements['figure'],2)
        self.assertEqual(len(sources),7)
        self.assertIn('444,445',html)
        self.assertIn('七、八、九路的后续复测',html)
        self.assertIn('48 个进程',html)
        self.assertIn('7 / 24',html)
    def test_new_groups(self):
        p=Path(__file__).parent/'matched-results/native-width-upper26.json'
        a=json.loads(p.read_bytes());q=reconstruct(a['batches'])
        self.assertEqual(set(q),{'7','8','9'})
        self.assertEqual([b['width']for b in a['batches']],[7,8,9,9,8,7])
        self.assertEqual(sum(z['frames']for z in q.values()),288000)
        self.assertGreater(q['9']['cpu10k'],q['7']['cpu10k'])
if __name__=='__main__':unittest.main()
