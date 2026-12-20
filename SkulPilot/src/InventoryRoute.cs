using System;

namespace SkulGym {
    // A proposed sequence of ordinary pickups. No reference to game objects:
    // the only way to advance is to observe the expected nine-slot readback.
    internal sealed class InventoryRoute {
        readonly string[] initial;
        readonly int a,b;
        readonly string spare;
        // Replace the lower-cost item first. Each open prefix can be undone
        // with a single pickup, even if the opportunity goes away.
        internal InventoryRoute(string[] slots,int first,int second,string floor){
            if(slots==null||slots.Length!=9||first<0||first>=9||second<0||second>=9||first==second||
               String.IsNullOrEmpty(floor)||String.IsNullOrEmpty(slots[first])||String.IsNullOrEmpty(slots[second])||
               slots[first]==slots[second]||Array.IndexOf(slots,floor)>=0||Array.Exists(slots,String.IsNullOrEmpty))
                throw new ArgumentException("No reversible trade");
            initial=(string[])slots.Clone();a=first;b=second;spare=floor;
        }
        // Return the number of completed exchanges, or -1 after any
        // unrelated mutation. Never assume UI acknowledgement means success.
        internal int Read(string[] slots){
            if(slots==null||slots.Length!=initial.Length)return -1;
            for(int j=0;j<initial.Length;j++)if(j!=a&&j!=b&&slots[j]!=initial[j])return -1;
            if(slots[a]==initial[a]&&slots[b]==initial[b])return 0;
            if(slots[a]==spare&&slots[b]==initial[b])return 1;
            if(slots[a]==spare&&slots[b]==initial[a])return 2;
            if(slots[a]==initial[b]&&slots[b]==initial[a])return 3;
            return -1;
        }
        // At prefixes 1 and 2 the displaced original is on the ground. On
        // cancellation keep the old multiset, regardless of slot order.
        internal string Next(int depth,bool cancel,out int slot){
            slot=-1;
            if(depth==0&&!cancel){slot=a;return spare;}
            if(depth==1){slot=cancel?a:b;return initial[a];}
            if(depth==2){slot=a;return initial[b];}
            return null;
        }
        internal static int Best(float[] gains,int predicted,float cost,out float advantage){
            advantage=0;
            if(gains==null||predicted<0||predicted>=gains.Length||cost<0)return -1;
            int target=predicted;float baseline=Math.Max(0,gains[predicted]);
            for(int i=0;i<gains.Length;i++){
                if(i==predicted||float.IsNaN(gains[i])||float.IsInfinity(gains[i]))continue;
                float net=gains[i]-baseline-cost;
                if(net>advantage){advantage=net;target=i;}
            }
            return target;
        }
    }
}
