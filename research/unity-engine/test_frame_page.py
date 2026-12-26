import unittest
from html.parser import HTMLParser
from collections import Counter
from frame_page import make

class Scope(HTMLParser):
    def __init__(self):
        super().__init__()
        self.elements=Counter()
        self.tags=[];self.links=[]
    def handle_starttag(self,tag,attrs):
        self.elements[tag]+=1
        if tag not in ('meta','br'):self.tags.append(tag)
        for name,value in attrs:
            if name.startswith('on')or name in ('href','src','action','srcdoc'):self.links.append(value)
    def handle_endtag(self,tag):
        if not self.tags or self.tags.pop()!=tag:raise ValueError(tag)
class Preview(unittest.TestCase):
    def test_frame_summary(self):
        content,sources=make()
        q=Scope();q.feed(content);q.close()
        self.assertEqual(q.tags,[])
        self.assertFalse(q.links)
        self.assertEqual(q.elements['section'],5)
        self.assertEqual(q.elements['figure'],2)
        self.assertEqual(q.elements['table'],4)
        self.assertEqual(q.elements['script'],0)
        self.assertIn('594,000',content)
        self.assertIn('7 路',content)
        self.assertIn('6 路',content)
        self.assertEqual(len(sources),5)
        self.assertEqual(make()[0],content)
if __name__=='__main__':unittest.main()
