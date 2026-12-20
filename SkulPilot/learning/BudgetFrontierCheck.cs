using System;
using System.Collections.Generic;
namespace SkulGym {
    internal static class BudgetFrontierCheck {
        static int checks;
        static double peak;
        static void Need(bool ok,string item){checks++;if(!ok)throw new Exception("Failed: "+item);}
        static double Exhaustive(int cash,int[] prices,float[][] rows,Func<int,float> heads,int i=0){
            if(i==rows.Length)return heads(cash);
            double best=double.NegativeInfinity,sum=0;
            for(int j=0;j<=rows[i].Length&&j*prices[i]<=cash;j++){
                best=Math.Max(best,sum+Exhaustive(cash-j*prices[i],prices,rows,heads,i+1));
                if(j<rows[i].Length)sum+=rows[i][j];
            }
            return best;
        }
        static float[] Rewards(int n,Random gen){
            var v=new float[n];
            for(int i=0;i<n;i++)v[i]=(gen.Next(-3,64))/8f;
            return v;
        }
        static void Main(){
            var gen=new Random(101119);int worlds=0;
            for(int q=0;q<480;q++){
                int[] prices={gen.Next(3,26),gen.Next(5,30),gen.Next(7,22)};
                var v=new[]{Rewards(gen.Next(1,6),gen),Rewards(gen.Next(1,6),gen),Rewards(gen.Next(1,6),gen)};
                var portfolio=new BudgetFrontier();
                for(int i=0;i<3;i++)portfolio.Add(prices[i],v[i]);
                int left=gen.Next(7,88),right=gen.Next(8,91),combo=left+right;
                int x=gen.Next(3,32),y=gen.Next(3,32);
                Func<int,float> rank=delegate(int b){return b>=combo?x+y:Math.Max(b>=left?x:0,b>=right?y:0);};
                float prev=-1;
                for(int cash=0;cash<=165;cash++){
                    var p=portfolio.Best(cash,rank);
                    double desired=Exhaustive(cash,prices,v,rank);
                    double err=Math.Abs(desired-p.utility);peak=Math.Max(peak,err);worlds++;
                    Need(err<=.00002,"exhaustive comparison");
                    Need(p.cost>=0&&p.cost<=cash&&p.utility>=prev,"feasibility and monotonicity");
                    prev=p.utility;
                }
            }
            Func<int,float> zero=delegate(int b){return 0f;};
            var boost=new BudgetFrontier();boost.Add(15,new float[]{4,4,4,4,4,4});
            Need(boost.Best(14,zero).utility==0&&boost.Best(15,zero).utility==4,"step boundary");
            Need(boost.Best(69,zero).steps==4&&boost.Best(79,zero).steps==5,"discrete residual");
            Need(boost.Best(90,zero).utility==boost.Best(190,zero).utility,"saturated");
            Func<int,float> rank100=delegate(int b){return b>=100?33:0;};
            Need(boost.Best(100,rank100).utility==33&&boost.Best(100,rank100).cost==0,"reserve for rank");
            Need(boost.Best(115,rank100).utility==37,"one level and evolution");
            for(int balance=1;balance<=20000;balance+=23){
                int cost=gen.Next(0,balance+1);
                var debit=BudgetFrontier.Debit(balance,cost,delegate(int v){return .01f;});
                Need(Math.Abs(debit-.01f*cost)<.00005,"constant shadow price");
                Func<int,float> slope=delegate(int v){return 1f/(100+v);};
                debit=BudgetFrontier.Debit(balance,cost,slope);
                Need(debit>=cost*slope(balance)-.00001f&&debit<=cost*slope(balance-cost)+.00001f,"monotone integral bounds");
            }
            Console.WriteLine("PASS tested budgets="+worlds+" checks="+checks+" maximum difference="+peak);
        }
    }
}
