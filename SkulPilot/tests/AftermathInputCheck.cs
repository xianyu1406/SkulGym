using System;
namespace SkulGym {
    internal static class AftermathInputCheck {
        static int n;
        static void Check(bool ok){if(!ok)throw new Exception("observation "+n);n++;}
        public static void Main(){
            var m=new AftermathInput();
            foreach(int key in new[]{0,4096,8192}){
                for(int j=0;j<240;j++){
                    Check(m.Choose(j,1,false,true,key,1,-1,11,4,.5,.016,false)==key);
                    Check(m.Choose(j,1,true,false,key,2,-1,11,4,.5,.016,true)==key);
                }
                Check(m.Choose(99,1,true,true,key,2,1,1,4,.5,.016,false)==key);
                Check(m.Choose(99,1,true,true,key,2,-1,1,4,.5,0,false)==key);
                Check(m.Choose(99,0,true,true,key,2,-1,1,4,.5,.015,false)==key);
                Check(m.Choose(99,1,true,true,key,2,-1,1,Double.NaN,.5,.015,false)==key);
            }
            foreach(int d in new[]{1,-1}){
                m.Reset();
                int expected=d==1?2:1;
                int last=0;
                for(int j=0;j<115;j++){
                    last=m.Choose(j,7,true,true,4096,last,-10,10,-3*d,.4,1.0/60,false);
                    Check(last==expected);
                }
                for(int j=115;j<135;j++)
                    last=m.Choose(j,7,true,true,4096,last,-10,10,-3*d,.4,1.0/60,false);
                Check(last==3-expected);
                Check(m.Choose(136,8,true,true,4096,last,-10,10,-3*d,.4,1.0/60,false)==expected);
                Check(m.Choose(146,8,true,true,4096,last,-10,10,-3*d,.4,1.0/60,true)==2048);
                Check(m.Choose(147,8,true,true,4096,last,-10,10,-3*d,.4,1.0/60,true)==0);
            }
            Console.WriteLine("PASS transition checks "+n);
        }
    }
}
