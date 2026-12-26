using System;
using SkulGym;
class BoundarySearchCheck {
    static int tests;
    static void Check(bool yes) {
        tests++;if(!yes)throw new Exception("boundary evidence "+tests);
    }
    static void Main(){
        foreach(int d in new[]{-1,1}) {
            var choice=new BoundarySearch();
            for(int t=0;t<2000;t++)Check(choice.Choose(t,3,"A",d,-50,50,t*.018f*d,.9f,d,1f/60)==d);
            choice.Reset();
            // No commanded translation or no elapsed game time must not burn effort.
            for(int t=0;t<480;t++)Check(choice.Choose(t,3,"A",d,-50,50,.1f,.9f,t<240?0:d,t<240?1f/60:0)==d);
            choice.Reset();
            int first=-1,second=-1,move=d;
            for(int t=0;t<300;t++){
                move=choice.Choose(t,3,"A",d,-50,50,.1f+(t%2)*.00001f,.9f,move,1f/60);
                if(move== -d&&first<0)first=t;
                if(move==0&&second<0)second=t;
            }
            Check(first>=119&&first<=121);Check(second>=239&&second<=242);Check(choice.Excluded==3);
            Check(choice.Choose(301,3,"B",d,-50,50,.1f,.9f,d,1f/60)==d);
            Check(choice.Excluded==0);
            for(int t=302;t<430;t++)choice.Choose(t,3,"B",d,-50,50,.1f,.9f,d,1f/60);
            Check(choice.Excluded!=0);
            Check(choice.Choose(430,3,"B",d,-52,50,.1f,.9f,d,1f/60)==d&&choice.Excluded==0);
            Check(choice.Choose(431,3,"B",-d,-52,50,.1f,.9f,d,1f/60)==-d);
            Check(choice.Choose(432,4,"B",d,-52,50,.1f,.9f,d,1f/60)==d);
            Check(choice.Choose(0,4,"B",d,-52,50,float.NaN,.9f,d,1f/60)==d);
        }
        Console.WriteLine("PASS "+tests+" boundary checks");
    }
}
