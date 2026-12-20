using System;
using System.IO;
using System.Globalization;
using System.Web.Script.Serialization;
namespace SkulGym {
    internal static class LiquidityCheck {
        static void Require(bool ok,string reason){if(!ok)throw new Exception(reason);}
        public static void Main(string[] args){
            var model=new JavaScriptSerializer().Deserialize<LiquidUse>(File.ReadAllText(args[0]));
            model.Validate();
            int count=0;double peak=0;
            foreach(string line in File.ReadLines(args[1])){
                var pieces=line.Split('\t');
                int chapter=Int32.Parse(pieces[0]),stage=Int32.Parse(pieces[1]),cash=Int32.Parse(pieces[2]),fee=Int32.Parse(pieces[3]);
                double reference=Double.Parse(pieces[4],CultureInfo.InvariantCulture);
                double result=model.Displaced(chapter,stage,cash,fee,0);
                peak=Math.Max(peak,Math.Abs(reference-result));count++;
                Require(result>=0&&result<=1,"range");
                Require(model.Displaced(chapter,stage,cash,fee,cash-fee+1)==1,"visible alternative");
                Require(model.Displaced(chapter,stage,cash,fee,cash-fee)==result,"exact budget");
                Require(model.Displaced(chapter,stage,cash+123,fee,0)<=result+1e-6,"more liquidity");
                Require(model.Displaced(chapter,stage,cash,fee+1,0)>=result-1e-6,"larger purchase");
            }
            Require(count==540&&peak<1e-6,"cross-language consistency");
            Require(model.Displaced(1,0,99,100,0)==1,"cannot cover");
            Require(model.Displaced(0,0,99999,1200,0)==1,"unknown phase");
            Require(model.Displaced(1,-1,10000,15,0)==1,"unobserved state");
            Require(model.Displaced(2,0,500,0,0)==1,"zero debit");
            bool invalid=false;model.observations[2]=model.observations[1]+1;
            try{model.Validate();}catch(ArgumentException){invalid=true;}
            Require(invalid,"invalid training observation");
            Console.WriteLine("PASS liquidity samples="+count+" max_error="+peak.ToString("G6",CultureInfo.InvariantCulture)+" and current purchase constraints");
        }
    }
}
