using System.IO;
namespace SkulGym {
    internal static class WindowJournal {
        internal static void Result(BinaryWriter w,ArrivalWindow.Outcome r,long ticks,ArrivalWindow model){
            w.Write((int)r.reason);w.Write(r.tested);w.Write(r.steps);w.Write(r.key);
            w.Write(r.branch);w.Write(r.wait);w.Write(r.minAdvance);w.Write(r.minContacts);
            w.Write(r.landingMin);w.Write(r.landingMax);w.Write(r.support);
            w.Write(r.suggested);w.Write(ticks);
            for(int i=0;i<r.tested;i++){
                var a=model.forecasts[i];
                w.Write(a.first);w.Write(a.contacts);w.Write(a.landing);w.Write(a.surface);
                w.Write(a.wall);w.Write(a.roof);w.Write(a.terrain);w.Write(a.steps);
                w.Write(a.launched);w.Write(a.unpriced);w.Write(a.low);w.Write(a.high);
            }
        }
    }
}
