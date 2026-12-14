// Stand-alone edge tests for the exact code compiled into the capture component.
using System;
namespace SkulGym {
    internal static class ClockChecks {
        static int Main(){
            float[] a={0f,-0.5f,1.03f,1000f,float.NaN,float.PositiveInfinity,float.NegativeInfinity};
            int[] expected={1,1,1,1,2,3,4};
            for(int i=0;i<a.Length;i++){
                int q;
                float v=MotionClock.Read(a[i],out q);
                if(q!=expected[i] || (q==1 ? v!=a[i] : v!=0f))throw new Exception("Unexpected clock conversion");
            }
            Console.WriteLine("PASS 7 Unity clock boundary cases");return 0;
        }
    }
}
