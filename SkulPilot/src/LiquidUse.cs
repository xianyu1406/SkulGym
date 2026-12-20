using System;
namespace SkulGym {
    // A development-only estimate of the share of a new debit likely to
    // displace other spending. This table contains no save or action history.
    [Serializable]
    internal sealed class LiquidUse {
#pragma warning disable 0649
        public int version;
        public string model;
        public int[] offsets,observations;
#pragma warning restore 0649
        public void Validate(){
            if(version!=1||model!="relative"||observations==null||offsets==null||offsets.Length<2||
               offsets[0]!=0||observations.Length%3!=0||offsets[offsets.Length-1]!=observations.Length)
                throw new ArgumentException("Unknown liquidity table");
            for(int i=1;i<offsets.Length;i++)if(offsets[i]%3!=0||offsets[i]<=offsets[i-1])
                throw new ArgumentException("Invalid liquidity group");
            for(int j=0;j<observations.Length;j+=3)
                if(observations[j]<0||observations[j]>8||observations[j+1]<=0||observations[j+2]<0||
                   observations[j+2]>observations[j+1])throw new ArgumentException("Invalid cash observation");
        }
        public float Displaced(int chapter,int stage,int cash,int price,int committed){
            if(chapter<1||chapter>5||stage<0||price<=0||cash<price||committed<0||cash-price<committed)return 1;
            int band=Math.Min(8,(chapter-1)*2+Math.Min(1,stage));
            double sum=1,mass=1;
            // Equal influence per development seed. Discount remote
            // stages; new live observations do not alter this population.
            for(int i=0;i+1<offsets.Length;i++){
                double confidence=0,acc=0,n=0;
                for(int j=offsets[i];j<offsets[i+1];j+=3){
                    int distance=band-observations[j];
                    double weight=1.0/(1+4*distance*distance);
                    double room=Math.Max(0,1-(double)observations[j+2]*cash/((double)price*observations[j+1]));
                    acc+=weight*room;n+=weight;confidence=Math.Max(confidence,weight);
                }
                if(n>0){sum+=confidence*acc/n;mass+=confidence;}
            }
            return (float)Math.Min(1,Math.Max(0,sum/mass));
        }
    }
}
