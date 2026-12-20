using System;
using System.IO;
using System.Web.Script.Serialization;
namespace SkulGym {
#pragma warning disable 0649
    class ForecastCheck {
        public float[] row;
        public float[] @out;
        static void Main(string[] args){
            var js=new JavaScriptSerializer();
            var model=js.Deserialize<ForecastNet>(File.ReadAllText(args[0]));
            if(!model.Ready())throw new InvalidDataException("invalid shape");
            int count=0;double worst=0,total=0;var y=new float[4];
            foreach(string line in File.ReadLines(args[1])){
                var test=js.Deserialize<ForecastCheck>(line);
                model.Forward(test.row,y);
                for(int j=0;j<4;j++){
                    double d=Math.Abs(test.@out[j]-y[j]);worst=Math.Max(worst,d);total+=d;count++;
                }
            }
            if(count<16||worst>2e-5)throw new Exception("forecast parity "+worst);
            Console.WriteLine("checked "+count+" predictions, max "+worst+" mean "+total/count);
        }
    }
#pragma warning restore 0649
}
