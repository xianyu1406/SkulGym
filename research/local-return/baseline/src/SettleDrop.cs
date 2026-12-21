using System;
namespace SkulGym {
    // A discard is a multi-step transaction. The pickup object can disappear
    // before all its coins reach the wallet. Reprice after seeing the payment.
    internal sealed class DelayedProceeds {
        int start,region,before,expected;
        bool waiting;
        internal int holds,requests,arrivals,timeouts;
        float duration,deviation;
        internal void Reset(){holds=requests=arrivals=timeouts=0;duration=127;deviation=12;waiting=false;}
        internal void Begin(int t,int room,int gold,int amount){
            if(amount<=0)return;
            start=t;region=room;before=gold;expected=amount;
            waiting=true;requests++;
        }
        internal bool Pending(int t,int room,int balance,bool combat){
            if(!waiting)return false;
            int elapsed=t-start;
            if(elapsed<0||room!=region||balance<before){waiting=false;return false;}
            if(balance-before>=expected){
                waiting=false;arrivals++;
                if(elapsed<230){
                    float rate=1f/Math.Min(16,arrivals+3);
                    deviation+=rate*(Math.Abs(duration-elapsed)-deviation);
                    duration+=rate*(elapsed-duration);
                }
                return false;
            }
            if(elapsed>=Math.Max(146,Math.Min(238,duration+3*deviation))){
                timeouts++;waiting=false;return false;
            }
            if(combat)return false;
            holds++;return true;
        }
    }
    public sealed partial class State {
        public int settlementHolds,saleRequests,settledSales,lateSales;
    }
    internal static partial class Pilot {
        static readonly DelayedProceeds collection=new DelayedProceeds();
        static void ReportSales(State s){
            s.settlementHolds=collection.holds;s.saleRequests=collection.requests;
            s.settledSales=collection.arrivals;s.lateSales=collection.timeouts;
        }
    }
}
