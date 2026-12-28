// Test exact restoration with non-integral edge quotes on the target runtime.
using System;
using System.Globalization;
using SkulGym;
using Deck=SkulGym.MotionWorld.Deck;
using Link=SkulGym.ContactPlanner.Link;

class QuoteRoundtrip {
    static int Main(){
        CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
        int attempts=0,failures=0;
        foreach(float price in new[]{0f,.125f,.1f,1.54f,7.77f,125.925f})
        foreach(float extra in new[]{.5f,1f,.07f,10.32f,110.1f,458.3749f}){
            var world=new MotionWorld(new[]{new Deck(-1,1,0,true,true),new Deck(2,5,3,true)},null,null);
            var link=new Link(0,1,4,0,3,price,0);
            var graph=new[]{new[]{link},new Link[0]};
            var p=new ContactPlanner(world,graph);
            var q=new ContactPlanner.LiftBid{exposed=true,addition=extra,
                  edge=new ContactPlanner.LiftBoundary{active=true,promise=link}};
            q.revised=ContactPlanner.Raise(q.edge.promise,q.addition);
            attempts++;
            try{
                p.ChangeQuote(q,true);
                p.ChangeQuote(q,false);
                if(!graph[0][0].Equals(link))throw new Exception("not restored");
                var changed=link;
                changed.goal=3.5f;
                graph[0][0]=changed;
                bool caught=false;
                try{p.ChangeQuote(q,true);}catch(InvalidOperationException){caught=true;}
                if(!caught||!graph[0][0].Equals(changed))throw new Exception("stale price overwrote link");
                graph[0][0]=link;
                p.ChangeQuote(q,true);
                var stale=graph[0][0];
                stale.price+=.25f;
                graph[0][0]=stale;
                caught=false;
                try{p.ChangeQuote(q,false);}catch(InvalidOperationException){caught=true;}
                if(!caught||!graph[0][0].Equals(stale))throw new Exception("stale restore");
            }catch(InvalidOperationException e){
                failures++;
                Console.WriteLine(String.Join("\t","failure",price.ToString("R"),extra.ToString("R"),
                                  graph[0][0].price.ToString("R"),e.Message));
            }
        }
        Console.WriteLine("attempts "+attempts+" failures "+failures);
        return failures==0?0:3;
    }
}
