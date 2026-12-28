"""Use only the past controls and geometry in a separate historical approximation."""
import hashlib,sys
from pathlib import Path
def patch(source,dest):
 s=source.read_text('utf8')
 def sub(a,b):
  nonlocal s
  if s.count(a)!=1:raise ValueError(a)
  s=s.replace(a,b)
 sub('var estimate=new MotionFeedback();','var estimate=new MotionFeedback();var spring=new ImpulseFeedback();')
 sub('estimate.Observe(x,prior);','''estimate.Observe(x,prior);
                Stage fromGraph;
                bool pad=x.ground&&stages.TryGetValue(version,out fromGraph)&&room==fromGraph.room&&x.surface>=0&&
                    x.surface<fromGraph.decks.Count&&fromGraph.decks[x.surface].pad;
                spring.Observe(x,pad,prior);''')
 sub('for(int k=0;k<4;k++){','for(int k=3;k<4;k++){')
 start=s.index('                        var other=plan.Fork(false);')
 stop=s.index('                    }\n                    processed++;',start)
 s=s[:start]+'''                        var bid=plan.Preview(body,goal,gx,d,x.form,spring.profile,spring.History);
                        var chosen=plan.Solve(body,goal,gx,d);
                        if(bid.inspected&&!chosen.Equals(bid.original))
                            throw new InvalidDataException("noncausal mutation");
                        int aim=chosen.first.valid?chosen.first.edge.target:-1;
                        int other=bid.adjust?bid.alternative.first.edge.target:aim;
                        Console.WriteLine(String.Join("\\t",t,room,version,x.surface,goal,F(gx),x.form,
                           spring.profile.Count,bid.within,bid.inspected?1:0,bid.exposed?1:0,aim,
                           bid.exposed?bid.edge.promise.source:-1,bid.exposed?bid.edge.promise.target:-1,
                           F(bid.edge.contact.x),F(bid.speed),F(bid.shift),bid.left,bid.middle,bid.right,
                           F(bid.leftCost),F(bid.midCost),F(bid.rightCost),F(bid.addition),
                           F(chosen.cost),F(bid.alternative.cost),bid.adjust?1:0,other,bid.changed?1:0,bid.steps));
''' +s[stop:]
 k='tick room version start goal goalX form count own inspected exposed base pad target x speed shift left center right costLeft costMiddle costRight addition baseValue newValue accepted proposal changed effort'
 lines=s.splitlines()
 for j,line in enumerate(lines):
  if 'Console.WriteLine("tick' in line:
   lines[j]='        Console.WriteLine("'+'\\t'.join(k.split())+'");'
 assert not dest.exists()
 with dest.open('x',encoding='utf8',newline='\n')as g:g.write('\n'.join(lines)+'\n')
 print('bound',hashlib.sha256(source.read_bytes()).hexdigest(),hashlib.sha256(dest.read_bytes()).hexdigest())
if __name__=='__main__':patch(*map(Path,sys.argv[1:]))
