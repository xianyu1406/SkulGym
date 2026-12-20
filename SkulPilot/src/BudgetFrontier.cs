using System;
using System.Collections.Generic;
namespace SkulGym {
    // A multiple-choice knapsack over mutually exclusive prefixes. Each
    // quoted upgrade tree is allowed to contribute a prefix, including zero.
    // The same bone can never pay for a head evolution and a second upgrade.
    internal sealed class BudgetFrontier {
        internal struct Plan {
            public int cost,steps;
            public float utility;
        }
        List<Plan> frontier=new List<Plan>{new Plan()};
        internal int Choices{get{return frontier.Count;}}
        public void Add(int unit,float[] increments){
            if(unit<=0||increments==null||increments.Length>64)throw new ArgumentException("Invalid menu");
            var map=new SortedDictionary<int,Plan>();
            float gain=0;
            for(int n=0;n<=increments.Length;n++){
                if(n>0){
                    float v=increments[n-1];
                    if(float.IsNaN(v)||float.IsInfinity(v))throw new ArgumentException("Invalid step");
                    gain+=v;
                }
                foreach(var row in frontier){
                    int cost=checked(row.cost+n*unit);
                    float u=row.utility+gain;Plan old;
                    if(!map.TryGetValue(cost,out old)||old.utility<u)
                        map[cost]=new Plan{cost=cost,steps=row.steps+n,utility=u};
                }
            }
            // Higher prices with no extra utility cannot improve a completion
            // whose value is non-decreasing in the remaining wallet.
            float best=float.NegativeInfinity;
            frontier=new List<Plan>(map.Count);
            foreach(var item in map.Values)if(item.utility>best){frontier.Add(item);best=item.utility;}
        }
        public Plan Best(int cash,Func<int,float> rest){
            if(cash<0||rest==null)throw new ArgumentException("Invalid budget");
            var chosen=new Plan{utility=float.NegativeInfinity};
            foreach(var row in frontier){
                if(row.cost>cash)break;
                float u=row.utility+rest(cash-row.cost);
                if(u>chosen.utility+1e-5f){chosen=row;chosen.utility=u;}
            }
            return chosen;
        }
        // Integrate the marginal value of liquidity over the proposed debit.
        // This avoids charging every coin the marginal price of the last one.
        public static float Debit(int before,int price,Func<int,float> unit){
            if(price<0||price>before||unit==null)throw new ArgumentException("Insufficient cash");
            if(price==0)return 0;
            int n=Math.Min(16,price);double value=0;
            for(int i=0;i<n;i++){
                int lo=(int)((long)price*i/n),hi=(int)((long)price*(i+1)/n);
                int mid=lo+(hi-lo)/2;
                value+=(hi-lo)*(double)unit(before-mid);
            }
            return (float)value;
        }
    }
}
