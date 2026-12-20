using System;
using System.Globalization;
namespace SkulGym {
    // Values express planning priorities, not probabilities or learned prices.
    // A complete-collection objective eventually has to pay for each remaining
    // item. Its ordering still depends on safety, liquidity and build utility.
    internal static class CollectionValue {
        static float Limit(float x,float lo,float hi){return Math.Max(lo,Math.Min(hi,x));}
        internal static float Rank(float now,float robust,float better,float share,bool evidence,
             int price,int balance,int reserve,int remaining,int total,bool named,bool finalObjective,
             float preference,float life,bool recoverable,out string detail){
            detail="not affordable";
            if(remaining<=0||total<remaining||balance<reserve||price<0||balance-reserve<price||reserve<0)return -9999;
            int free=Math.Max(1,balance-reserve);
            float fraction=price/(float)free;
            float scarcity=Limit((remaining-1f)/Math.Max(1,total-1),0,1);
            float priority=Limit(preference,.5f,1.8f);
            float stayAlive=1+(1-Limit(life,0,1))*2;
            float local=now<0?Limit(now*stayAlive*(recoverable?.23f:1),-180,0):Math.Min(95,now);
            float future=evidence?Limit(robust+.16f*better+8*(share-.5f),-22,18):-7;
            // Pool quality is an ordering consideration. Its downside diminishes
            // as the player approaches the requested collection.
            float pool=future*(.2f+.8f*scarcity);
            float valueOfGoal=(8+14*(1-scarcity)+(named?8:0))*priority;
            float liquidity=fraction*(6+29*scarcity);
            float score=pool+.45f*local+valueOfGoal-liquidity;
            // With no outstanding win, rescue or boss objective, unlocking an
            // eligible entry is progress even if the current build is weaker.
            // Retain alternatives' ordering and every hard spending constraint.
            if(finalObjective)score=1+Math.Max(0,score)+.6f*(float)Math.Tanh(score/20);
            detail=String.Format(CultureInfo.InvariantCulture,
              "state utility={0:F2} build={1:F2} pool={2:F2} objective={3:F2} liquidity={4:F2} missing={5}/{6} reserved={7} final={8}",
              score,local,pool,valueOfGoal,liquidity,remaining,total,reserve,finalObjective);
            return score;
        }
    }
}
