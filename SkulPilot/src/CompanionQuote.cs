using System;
namespace SkulGym {
    // One value per alternative in the same state, independent of which slot it occupies.
    internal struct CompanionQuote {
        internal readonly float raw,usable,prior;
        internal float Total {get{return usable+prior;}}
        internal CompanionQuote(float raw,float usable,float prior){
            this.raw=raw;this.usable=usable;this.prior=prior;
        }
        internal static float Base(int grade,bool preferred){
            return 35+10*grade+(preferred?42:0);
        }
        internal static float Delta(CompanionQuote candidate,CompanionQuote equipped){
            return candidate.Total-equipped.Total;
        }
    }
}
