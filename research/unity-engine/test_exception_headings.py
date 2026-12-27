import unittest
from exception_headings import expanded,align

class ExceptionHeadings(unittest.TestCase):
    def test_plain_heading(self):
        lines=['NullReferenceException','  at (wrapper managed-to-native) UnityEngine.Component.get_gameObject(UnityEngine.Component)',
               ' at Things.Widget.OnDestroy () [0x00]','',
               'System.NullReferenceException: a message','  at Motion.Controller.Action ()']
        q=expanded(lines)
        self.assertEqual([q['old'],q['added'],q['total']],[1,1,2])
        self.assertEqual(q['records'][0]['line'],1)
        self.assertEqual(q['records'][0]['wrapped'],['UnityEngine.Component.get_gameObject'])
        self.assertEqual(q['records'][0]['method'],'Things.Widget.OnDestroy')
        callbacks=[dict(kind='Exception',method="Things.Widget:OnDestroy()"),dict(kind="Exception",method="Motion.Controller.Action")]
        self.assertTrue(align(q["records"],callbacks)["identical"])
        self.assertFalse(align(q["records"],list(reversed(callbacks)))["identical"])
    def test_no_guess_from_unstructured_text(self):
        q=expanded(['Exception','ordinary message','prefix NullReferenceException','  at Hello.Test ()',
                    'OperationException: known','', 'NullReferenceException (unknown)'])
        self.assertEqual(q["total"],1)
        self.assertFalse(align(q['records'],[dict(kind='Exception',method='X')])['identical'])
    def test_unrecognized_wrapper_is_not_silently_accepted(self):
        row=expanded(['Exception','  at (wrapper dynamic-method) A.Call()','  at B.Call()'])
        self.assertFalse(align(row['records'],[dict(kind='Exception',method='B.Call')])['identical'])
if __name__=='__main__':unittest.main()
