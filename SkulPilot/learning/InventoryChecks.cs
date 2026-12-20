using System;
using System.Linq;

namespace SkulGym {
class InventoryChecks {
    static void Check(bool ok){if(!ok)throw new Exception("exchange test failed");}
    static string[] Names(){return Enumerable.Range(0,9).Select(x=>"item"+x).ToArray();}
    static void Exchange(InventoryRoute plan,string[] now,ref string floor,int depth,bool cancel){
        int slot;string needed=plan.Next(depth,cancel,out slot);
        Check(slot>=0&&slot<9&&floor==needed);
        var held=now[slot];now[slot]=floor;floor=held;
    }
    static void Main(string[] args){
        int cases=0,confirmed=0,unknown=0;
        for(int a=0;a<9;a++)for(int b=0;b<9;b++){
            if(a==b)continue;
            for(int undo=0;undo<=3;undo++){
                var now=Names();string floor="extra";
                var route=new InventoryRoute(now,a,b,floor);
                for(int i=0;i<undo;i++){
                    Check(route.Read(now)==i);Exchange(route,now,ref floor,i,false);
                }
                if(undo==1||undo==2)Exchange(route,now,ref floor,undo,true);
                int final=undo<2?0:3;Check(route.Read(now)==final);
                Check(floor=="extra"&&now.OrderBy(x=>x).SequenceEqual(Names()));
                Check(now[a]==Names()[undo<2?a:b]&&now[b]==Names()[undo<2?b:a]);
                var interrupted=(string[])now.Clone();
                int k=Enumerable.Range(0,9).First(y=>y!=a&&y!=b);interrupted[k]="mutation";
                Check(route.Read(interrupted)==-1);
                cases++;
            }
            var gains=new float[9];gains[a]=10;gains[b]=18;
            float advantage;Check(InventoryRoute.Best(gains,a,7,out advantage)==b && advantage==1);
            Check(InventoryRoute.Best(gains,a,8,out advantage)==a && advantage==0);
            gains[b]=float.NaN;Check(InventoryRoute.Best(gains,a,3,out advantage)==a);
            var incorrect=Names();bool rejected=false;
            try{new InventoryRoute(incorrect,a,b,incorrect[3]);}catch(ArgumentException){rejected=true;}Check(rejected);
        }
        foreach(var line in System.IO.File.ReadLines(args[0])){
            var p=line.Trim().Split(' ').Select(int.Parse).ToArray();
            int slot=SlimeSlot.Predict(p[0],p[1],p[2],p[3],p[4]);
            Check(slot>=0&&slot<p[4]);Check(slot==p[5]);
            if(p[6]<0)unknown++;else {Check(p[6]==1);confirmed++;}
        }
        Check(SlimeSlot.Predict(1,0,0,0,9)<0&&SlimeSlot.Predict(1,1,0,0,0)<0);
        Console.WriteLine("PASS reversible="+cases+" identified="+confirmed+" unresolved="+unknown);
    }
}
}
