using System;
using System.IO;
using System.Globalization;
using System.Diagnostics;
namespace SkulGym {
    internal static class Timing {
        static float[] Vector(BinaryReader f,int size){
            var x=new float[size];for(int i=0;i<size;i++)x[i]=f.ReadSingle();return x;
        }
        static void Main(string[] args){
            var net=new ForecastNet();
            using(var f=new BinaryReader(File.OpenRead(args[0]))){
                net.version=1;net.dimensions=new int[]{64,48,24,4};
                net.b0=Vector(f,48);net.w0=Vector(f,3072);
                net.b1=Vector(f,24);net.w1=Vector(f,1152);
                net.b2=Vector(f,4);net.w2=Vector(f,96);
                if(!net.Ready()||f.BaseStream.Position!=f.BaseStream.Length)throw new Exception("network layout");
            }
            float[][] array;
            using(var f=new BinaryReader(File.OpenRead(args[1]))){
                if(f.BaseStream.Length%256!=0||f.BaseStream.Length<262144)throw new Exception("input");
                array=new float[f.BaseStream.Length/256][];
                for(int i=0;i<array.Length;i++)array[i]=Vector(f,64);
            }
            var result=new float[4];
            using(var w=new BinaryWriter(File.Open(args[2],FileMode.CreateNew))){
                foreach(var a in array){net.Forward(a,result);foreach(var s in result)w.Write(s);}
            }
            using(var file=new StreamWriter(File.Open(args[3],FileMode.CreateNew))){
                file.WriteLine("n\titeration\tus");
                foreach(var n in new[]{1,2,4,8,16,32,64,128,256,512,1024}){
                    int loop=Math.Max(1,64/n);
                    for(int r=-4;r<64;r++){
                        int offset=((r+4)*n)%array.Length;
                        long t=Stopwatch.GetTimestamp();
                        for(int j=0;j<loop;j++)for(int i=0;i<n;i++)net.Forward(array[(i+offset)%array.Length],result);
                        long elapsed=Stopwatch.GetTimestamp()-t;
                        if(r>=0)file.WriteLine(n+"\t"+r+"\t"+(elapsed*(1000000.0/Stopwatch.Frequency)/loop).ToString("R",CultureInfo.InvariantCulture));
                    }
                }
            }
        }
    }
}
