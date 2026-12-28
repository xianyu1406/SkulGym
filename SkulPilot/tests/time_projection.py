"""Extend the old standalone diagnostic without loading the game."""
from pathlib import Path
import sys
def generate(p,out):
 s=p.read_text(encoding='utf-8-sig')
 def sub(a,b):
  nonlocal s
  if s.count(a)!=1:raise ValueError(a)
  s=s.replace(a,b)
 sub("                        var chosen=plan.Solve(body,goal,gx,d);","""                        var gate=plan.CompareTimes(body,d,ref bid);
                        var chosen=plan.Solve(body,goal,gx,d);""")
 sub('bid.changed?1:0,bid.steps));', """bid.changed?1:0,bid.steps,
                            gate.contrasted?1:0,gate.rawTarget,gate.directTicks,bid.edge.ticks,
                            bid.leftEnd.ticks,bid.midEnd.ticks,bid.rightEnd.ticks,
                            F(bid.leftEnd.x),F(bid.midEnd.x),F(bid.rightEnd.x),
                            gate.left,gate.middle,gate.right,gate.votes));""")
 sub('\\tchanged\\teffort");','\\tchanged\\teffort\\tcompared\\trawTarget\\tdirectTicks\\tprefixTicks\\tleftTicks\\tcenterTicks\\trightTicks\\tleftX\\tcenterX\\trightX\\tleftSlack\\tcenterSlack\\trightSlack\\tvotes");')
 with out.open("x",encoding="utf8",newline="\n")as f:f.write(s)
if __name__=="__main__":generate(*map(Path,sys.argv[1:]))