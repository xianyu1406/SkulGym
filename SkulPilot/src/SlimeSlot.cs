using System;
namespace SkulGym {
    // Read an independent copy of the local game rule. This method never
    // advances a live random stream, reads a pending drop, or edits inventory.
    internal static class SlimeSlot {
        public static int Predict(int seed,int chapter,int stage,int path,int count){
            if(count<=0||count>9||chapter<1||stage<0||path<0)return -1;
            int key=unchecked(seed-699075432+chapter*256+stage*16+path);
            return new Random(key).Next(0,count);
        }
    }
}
