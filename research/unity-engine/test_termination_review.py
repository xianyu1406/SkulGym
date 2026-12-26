import unittest
from termination_review import entries,BEGIN,END,FIRST,DISABLE
class Evidence(unittest.TestCase):
    def trace(self,owner):
        return ['NullReferenceException: example','  at '+owner+' ()','']
    def test_no_markers(self):
        x=entries(self.trace(FIRST)+self.trace(DISABLE))
        self.assertFalse(x['bounded']);self.assertEqual(x['adjacent'],1)
        self.assertEqual(x['events'][0]['stage'],'without_boundaries')
    def test_markers(self):
        x=entries(self.trace(DISABLE)+[BEGIN]+self.trace(FIRST)+[END]+self.trace(DISABLE))
        self.assertEqual([h['stage']for h in x['events']],['before_close','between','after_quit_marker'])
        self.assertTrue(x['bounded'])
    def test_corrupted(self):
        for marks in ([END,BEGIN],[BEGIN,BEGIN,END],[BEGIN],[]):
            self.assertFalse(entries(list(marks)+self.trace(DISABLE))['bounded'])
    def test_later_scene(self):
        q=entries(self.trace(DISABLE)+['[Load Stage] Castle, stage'])
        self.assertTrue(q['events'][0]['later_scene'])
if __name__=='__main__':unittest.main()
