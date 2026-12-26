import unittest
from objective_history import conclusion
class GameCredit(unittest.TestCase):
    def run_step(self,**changes):
        row=dict(n=312,requested='secret',status='victory',difficulty=3,recorded_dark=3,recorded_king=True,dark_tick=110,
                king_tick=220,goal=False,remaining=['equipment'],waiting=0,missing=5,dark=True,king=True,encounter=True)
        return conclusion({**row,**changes})
    def test_reopened_progress_does_not_substitute_this_attempt(self):
        a=self.run_step()
        self.assertTrue(a['confirmed']);self.assertFalse(a['met'])
        b=self.run_step(dark_tick=-1,dark=False,encounter=False)
        self.assertFalse(b['confirmed']);self.assertTrue(b['king_this_run'])
    def test_order_and_terminal(self):
        for k,v in [('status','death'),('king_tick',90),('king_tick',420),('dark_tick',0),('recorded_king',False),('missing',0)]:
            with self.assertRaises(ValueError,msg=k):self.run_step(**{k:v})
    def test_victory_only(self):
        a=self.run_step(requested='mirror',dark_tick=-1,king_tick=-1,king=False,dark=False,goal=True,remaining=[],missing=0)
        self.assertTrue(a['met']);self.assertTrue(a['confirmed'])
if __name__=='__main__':unittest.main()
