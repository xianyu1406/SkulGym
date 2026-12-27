using System;
using SkulGym;
class CompanionCheck {
    static int checks;
    static void Require(bool ok){if(!ok)throw new InvalidOperationException("check "+checks);checks++;}
    static CompanionQuote Sample(int k){
        float raw=CompanionQuote.Base(k%4,k%3==0);
        return new CompanionQuote(raw,k%7==0?raw*.7f:raw,(k%11-5)*.27f);
    }
    public static int Main(){
        for(int i=0;i<90;i++){
            var x=Sample(i);Require(CompanionQuote.Delta(x,x)==0);
            for(int j=0;j<90;j++){
                var y=Sample(j);float delta=CompanionQuote.Delta(x,y);
                Require(delta==-CompanionQuote.Delta(y,x));
                var z=Sample((i*91+j*17)%90);
                Require(Math.Abs(delta+CompanionQuote.Delta(y,z)+CompanionQuote.Delta(z,x))<.00006f);
                Require(!(delta>4&&CompanionQuote.Delta(y,x)>4));
            }
        }
        // Different grades and experience under the same non-price conditions.
        float low=CompanionQuote.Base(2,true),high=CompanionQuote.Base(3,true);
        var a=new CompanionQuote(low,low,0);
        var b=new CompanionQuote(high,high,1.3494835f);
        Require(CompanionQuote.Delta(a,b)<0);Require(CompanionQuote.Delta(b,a)>4);
        Require(CompanionQuote.Delta(a,new CompanionQuote())>4);
        Console.WriteLine("Reciprocal comparison PASS "+checks);return 0;
    }
}
