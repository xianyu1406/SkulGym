namespace SkulGym {
    // An aggregate keyboard query should also see an actual, already committed
    // press on the simulation's virtual device. Never infer held from intent.
    internal static class DeviceAggregate {
        const int all=(1<<18)-1;
        internal static bool HasInput(int frame,int binding,int sampled,int requested,int held){
            return frame>=0 && binding==frame && sampled==all && held>0 &&
                held<=all && (held&3)!=3 && (held&12)!=12 && held==requested;
        }
        internal static bool Read(bool device,bool merge,int frame,int binding,int sampled,int requested,int held){
            return device || merge&&HasInput(frame,binding,sampled,requested,held);
        }
    }
}
