from pathlib import Path
import json,unittest
from workload_report import load,render,HERE

class LocalReport(unittest.TestCase):
    def test_structure(self):
        data,sources=load(HERE/'matched-results')
        page=render(data)
        self.assertGreaterEqual(len(sources),10)
        self.assertIn('1,188,000',page)
        self.assertEqual(page.count('<script>'),1)
        self.assertNotIn('@@',page)
        self.assertNotIn('http:',page)
        self.assertEqual(page.count('<table>'),page.count('</table>'))
        self.assertEqual(page.count('<section'),page.count('</section>'))
        self.assertNotIn('file://',page)
        self.assertNotIn('src=',page)
    def test_selections(self):
        data,_=load(HERE/'matched-results')
        for g in data['cohorts']:
            for how,s in g['panels'].items():
                for j,p in enumerate(s):
                    row=p['selected'];w=row['width'];k='cold_hz'if how=='cold'else'active_hz'
                    self.assertLessEqual(w,j+1)
                    self.assertEqual(row,p['rows'][w-1])
                    self.assertGreaterEqual(row[k],p['best']*.97)
                    self.assertEqual([r['width']for r in p['rows']],list(range(1,j+2)))
        self.assertEqual([g['panels']['throughput'][-1]['selected']['width']for g in data['cohorts']],[7,7])
        self.assertEqual([g['panels']['cold'][-1]['selected']['width']for g in data['cohorts']],[5,6])
