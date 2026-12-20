using System;

namespace SkulGym {
class BudgetChecks {
    static int n;
    static void Check(bool x){n++;if(!x)throw new Exception("Bad objective ordering "+n);}
    static float Rank(float live,float durable,int price,int wallet,int reserve,int left,bool focused,bool final,float preference,float hp=1,bool reversible=false){
        string detail;
        return CollectionValue.Rank(live,durable,0,.5f,true,price,wallet,reserve,left,72,focused,final,preference,hp,reversible,out detail);
    }
    static void Main(){
        for(int left=1;left<=72;left++){
            for(int price=100;price<=2400;price+=100){
                int free=price*2;
                Check(Rank(100,22,price,price,1,left,true,true,1)<0);
                Check(Rank(-300,-22,price,price,0,left,false,true,.5f)>0);
                Check(Rank(-100,-20,price,free,0,left,true,false,.5f,.1f)<0);
                float baseValue=Rank(0,0,price,free,0,left,false,false,1);
                Check(Rank(1,0,price,free,0,left,false,false,1)>baseValue);
                Check(Rank(0,0,price,free,0,left,true,false,1)>baseValue);
                Check(Rank(0,0,price,free,0,left,false,false,1.6f)>baseValue);
                Check(Rank(0,0,price,free,0,left,false,false,.6f)<baseValue);
                Check(Rank(0,0,price,free,0,left,false,false,1)==baseValue);
                Check(Rank(0,0,price,free+50,0,left,false,false,1)>baseValue);
                Check(Rank(0,0,price,free,100,left,false,false,1)<baseValue);
                Check(Rank(-80,0,price,free,0,left,false,false,1,1,true)>Rank(-80,0,price,free,0,left,false,false,1));
                if(left<72)Check(Rank(0,0,price,free,0,left+1,false,false,1)<baseValue);
            }
        }
        Check(Rank(20,18,500,500,0,0,false,true,1)<0);
        Check(Rank(20,18,500,500,0,73,false,true,1)<0);
        Console.WriteLine("PASS state objective comparisons "+n);
    }
}
}
