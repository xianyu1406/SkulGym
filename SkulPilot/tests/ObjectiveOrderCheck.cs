using System;
using SkulGym;
class ObjectiveOrderCheck {
    public static void Main(){
        int checks=0;
        foreach(bool native in new[]{true,false})
            foreach(bool tracing in new[]{true,false})
                foreach(bool eligible in new[]{true,false}){
                    bool selected=ConcurrentObjectives.RequireOpponent(native,tracing,eligible);
                    if(selected!=(tracing?eligible:native))throw new Exception("scope");
                    checks++;
                }
        for(int i=-1;i<=4096;i++){
            if(!ConcurrentObjectives.YieldsToCombat(true,i))throw new Exception("reference");
            if(ConcurrentObjectives.YieldsToCombat(false,i)!=(i>=0))throw new Exception("eligible");
            checks+=2;
        }
        foreach(int bad in new[]{ConcurrentObjectives.Unexamined,-4,Int32.MinValue}){
            bool failed=false;
            try{ConcurrentObjectives.YieldsToCombat(false,bad);}catch(ArgumentException){failed=true;}
            if(!failed)throw new Exception("invalid selector output accepted");
            checks++;
        }
        Console.WriteLine("PASSED "+checks+" selector handoff checks");
    }
}
