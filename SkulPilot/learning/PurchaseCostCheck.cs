using System;

namespace SkulGym {
class PurchaseCostCheck {
    static void Require(bool ok) { if(!ok)throw new Exception("purchase consistency"); }
    static void Main() {
        int tested=0,strict=0;
        float[] costs={0f,.00009f,.0012f,.017f,.02885f};
        int[] prices={0,190,320,430,550,830,1140,1460,1800,2240,2950,3890,12000};
        foreach(float k in costs)foreach(int price in prices) {
            float expense=k*price;
            for(int j=-256;j<=8192;j++){
                float gross=j/32f;
                float old=Math.Max(0f,gross-4-expense);
                foreach(bool occupied in new[]{false,true}) {
                    float live=PurchaseCost.Threshold(occupied,expense);
                    float expected=PurchaseCost.KnownOffer(occupied,gross,expense);
                    Require(live==((occupied?4:0)+expense));
                    if(occupied)Require(expected==old);
                    else {
                        Require(expected==Math.Max(0f,gross-expense));
                        Require(expected>=old && expected<=old+4.00004f);
                        if(expected>old)strict++;
                    }
                    if(Math.Abs(gross-live)>0.00004f)Require((gross>live)==(expected>0));
                    tested++;
                }
            }
        }
        Require(PurchaseCost.KnownOffer(false,5.0f,3.0f)==2);
        Require(PurchaseCost.KnownOffer(true,5.0f,3.0f)==0);
        if(strict==0)throw new Exception("missing empty slot validation");
        Console.WriteLine("PASS purchase and shelf consistency checks="+tested+" corrected option values="+strict);
    }
}
}
