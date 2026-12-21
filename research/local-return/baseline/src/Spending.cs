using System;
namespace SkulGym {
    internal static partial class Pilot {
        // Re-check the actual in-game interaction focus immediately before paying.
        static int AuthorizeSpending(State s,int keys){
            if((keys&Use)==0||s.objectCount<=0)return keys;
            for(int i=0;i<s.objectCount;i++){
                if(s.currency[i]!="DarkQuartz"||s.prices[i]<=0||!s.objectNames[i].StartsWith("DroppedGear/"))continue;
                if(s.interacting!=s.objectIds[i] && !Popup(s,i) && (s.interacting!=0||Math.Abs(X(s,i)-s.footX)>1.6f||Math.Abs(Y(s,i)-s.footY)>2f))continue;
                Bid q;
                bool explicitChoice=offers.TryGetValue(s.objectIds[i],out q) && q.price==s.prices[i] && q.offer==s.stock[i] && q.value>0 && q.action.StartsWith("unlock ");
                if(!explicitChoice || !AllowUnlock(s,s.stock[i].Split('|'),q)){
                    Why="protect pool";return keys&~Use;
                }
            }
            return keys;
        }
    }
}
