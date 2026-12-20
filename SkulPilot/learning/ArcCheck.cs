using System;
using System.IO;
using System.Web.Script.Serialization;
using System.Globalization;
namespace SkulGym {
    internal class ArcCheck {
        public static void Main(string[] args){
            System.Threading.Thread.CurrentThread.CurrentCulture=CultureInfo.InvariantCulture;
            var model=new JavaScriptSerializer().Deserialize<TransitModel>(File.ReadAllText(args[0]));model.Check();
            int count=0;float err=0;
            foreach(var line in File.ReadLines(args[1])){
                float[] data=Array.ConvertAll(line.Split(' '),x=>float.Parse(x,CultureInfo.InvariantCulture));
                if(data.Length!=model.width+3)throw new InvalidDataException();
                float a,b,c;model.Predict(data,out a,out b,out c);count++;
                err=Math.Max(err,Math.Max(Math.Abs(a-data[43]),Math.Max(Math.Abs(b-data[44]),Math.Abs(c-data[45]))));
            }
            Console.WriteLine("windows="+count+" max_abs="+err.ToString("G8"));
            if(err>5e-6 || count==0||float.IsNaN(err))throw new InvalidDataException();
        }
    }
}
