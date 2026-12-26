import unittest,copy,json
from pathlib import Path
from objective_contention import verify,count
class ObjectiveWindow(unittest.TestCase):
    def setUp(self):self.doc=json.loads((Path(__file__).parent/'matched-results/contention27.json').read_bytes())
    def test_all_opportunities(self):
        result=verify(self.doc)
        self.assertEqual([result[m]['credited']for m in ('presence','action')],[1,2])
        self.assertEqual(sum(v['controls']for v in result.values()),264000)
        self.assertEqual(len(self.doc['prefix']),6)
    def test_cannot_replace_failed_arm(self):
        for k,v in [('after',39),('journal_confirmed',True),('sample_errors',1),('eligible_opponents',1)]:
            doc=copy.deepcopy(self.doc);doc['attempts'][0][k]=v
            with self.assertRaises(ValueError):count(doc)
        self.doc['prefix'].pop()
        with self.assertRaises(ValueError):count(self.doc)
if __name__=='__main__':unittest.main()
