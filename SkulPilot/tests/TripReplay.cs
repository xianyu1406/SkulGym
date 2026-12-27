// Read rows recovered by replay_trips.py. A missing status is not
// guessed: the opportunity rate uses the elapsed-control approximation.
using System;
using System.IO;
using System.Globalization;
using System.Collections.Generic;
using SkulGym;
class TripReplay {
    static int I(string s){return int.Parse(s,CultureInfo.InvariantCulture);}
    static float F(string s){return float.Parse(s,CultureInfo.InvariantCulture);}
    static string R(float x){return x.ToString("R",CultureInfo.InvariantCulture);}
    public static int Main(){
        CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
        string line;
        var history=new TripBudget();
        int previous=-1;float lastLoss=0;
        Console.WriteLine("tick\troom\tgoal\tgain\tdetour\tprice\texposure\tclock\tbarrier\tboth");
        while((line=Console.ReadLine())!=null){
            var a=line.Split('\t');
            int tick=I(a[0]),room=I(a[1]),id=I(a[2]);
            float total=F(a[3]);
            if(tick<=previous)throw new InvalidDataException("order");
            for(int t=previous+1;t<tick;t++)history.Begin(t,room,lastLoss,true);
            history.Begin(tick,room,total,true);
            previous=tick;lastLoss=total;
            if(id==0)continue;
            float x=F(a[4]),y=F(a[5]),targetX=F(a[6]),targetY=F(a[7]);
            float width=Math.Max(.35f,2*F(a[8])),reach=Math.Max(width,F(a[9]));
            float benefit=F(a[10]),speed=F(a[11]);
            float extra=float.PositiveInfinity;
            for(int j=12;j<a.Length;j+=2)extra=Math.Min(extra,TripBudget.Detour(x,y,targetX,targetY,F(a[j]),F(a[j+1]),reach));
            if(float.IsInfinity(extra))throw new InvalidDataException("no alternative");
            float distance=TripBudget.Distance(x,y,targetX,targetY);
            var full=history.Price(id,targetX,targetY,distance,width,extra,speed,benefit,false);
            var clock=history.Price(id,targetX,targetY,distance,width,extra,speed,benefit,false,true,false);
            var risk=history.Price(id,targetX,targetY,distance,width,extra,speed,benefit,false,false,true);
            if(full.defer!=(clock.defer||risk.defer))throw new Exception("factor");
            Console.WriteLine(String.Join("\t",tick,room,id,R(benefit),R(extra),R(full.opportunity),R(full.exposure),
                       clock.defer?1:0,risk.defer?1:0,full.defer?1:0));
            // Always use the recorded action. Do not fabricate a future
            // position or reward after the first diverging recommendation.
            history.Attempt(id,targetX,targetY,distance,width);
        }
        return 0;
    }
}
