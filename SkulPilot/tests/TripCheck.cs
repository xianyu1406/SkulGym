using System;
using SkulGym;
class TripCheck {
    static int n=0;
    static void Check(bool ok){n++;if(!ok)throw new Exception("failed "+n);}
    public static int Main(){
        foreach(float offset in new float[]{0,-90,1.25f})
        foreach(float direction in new float[]{-1,1}){
            float here=offset,there=offset-21*direction,exit=offset+24*direction;
            var cost=new TripBudget();
            float alt=TripBudget.Detour(here,0,there,0,exit,0,1);
            Check(Math.Abs(alt-40)<.001f);
            Check(TripBudget.Detour(here,0,offset+3*direction,0,exit,0,1)==0);
            cost.Begin(0,1,873,true);
            Check(!cost.Price(2,there,0,21,1,alt,.1f,1,false).defer);
            for(int k=1;k<=1000;k++)cost.Begin(k,1,873+k/100,true);
            Check(Math.Abs(cost.Rate-.01)<.0001);
            Check(cost.Price(2,there,0,21,1,alt,.1f,1,false).defer);
            Check(!cost.Price(2,there,0,21,1,alt,.1f,10,false).defer);
            Check(!cost.Price(2,there,0,21,1,alt,.1f,1,true).defer);
            Check(!cost.Price(2,there,0,21,1,0,.1f,1,false).defer);
            Check(!cost.Price(2,there,0,21,1,alt,.1f,1,false,false,true).defer);
            for(int j=1;j<=8;j++){
                cost.Begin(1000+j,1,883+j*4,true);
                cost.Attempt(2,there,0,2.1f,1);
                if(j==2)Check(!cost.Price(2,there,0,2.1f,1,0,.1f,.15f,false).defer);
            }
            Check(cost.Price(2,there,0,2.1f,1,0,.1f,10,false).defer);
            Check(!cost.Price(2,there,0,2.1f,1,0,.1f,10,true).defer);
            Check(!cost.Price(2,there,0,2.1f,1,0,.1f,10,false,true,false).defer);
            Check(!cost.Price(2,there+2,0,2.1f,1,0,.1f,10,false).defer);
            Check(!cost.Price(3,there,0,2.1f,1,0,.1f,10,false).defer);
            cost.Begin(1010,2,975,true);
            Check(!cost.Price(2,there,0,2.1f,1,0,.1f,10,false).defer);
            cost.Begin(1011,2,1100,false);
            Check(!cost.Price(2,there,0,20,1,alt,.1f,1,false).defer);
            cost.Begin(0,2,100,true);Check(cost.Rate==0);
        }
        Console.WriteLine("Optional travel checks "+n);
        return 0;
    }
}
