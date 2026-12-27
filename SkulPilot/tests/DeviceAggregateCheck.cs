using System;
namespace SkulGym {
    internal static class DeviceAggregateCheck {
        static int tests;
        static void Assert(bool ok){if(!ok)throw new Exception("device "+tests);tests++;}
        public static void Main(){
            const int full=262143;
            for(int k=0;k<=full;k++){
                bool legal=k!=0&&(k&3)!=3&&(k&12)!=12;
                Assert(DeviceAggregate.Read(false,true,10,10,full,k,k)==legal);
                Assert(!DeviceAggregate.Read(false,false,10,10,full,k,k));
                Assert(!DeviceAggregate.Read(false,true,10,10,full,0,k));
                Assert(!DeviceAggregate.Read(false,true,10,10,full,k,0));
                Assert(!DeviceAggregate.Read(false,true,10,9,full,k,k));
                Assert(!DeviceAggregate.Read(false,true,10,11,full,k,k));
                Assert(!DeviceAggregate.Read(false,true,10,10,full-1,k,k));
                Assert(DeviceAggregate.Read(true,false,10,9,0,k,0));
                Assert(DeviceAggregate.Read(true,true,10,10,full,k,k));
            }
            Assert(!DeviceAggregate.Read(false,true,0,0,full,full+1,full+1));
            Assert(!DeviceAggregate.Read(false,true,0,0,full,1,2));
            Assert(!DeviceAggregate.Read(false,true,-1,-1,full,1,1));
            Console.WriteLine("PASS virtual and physical input "+tests);
        }
    }
}
