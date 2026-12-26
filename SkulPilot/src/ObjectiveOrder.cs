using System;
namespace SkulGym {
    // A controller can report a busy activity without producing an action for it.
    // Only allow an interrupted objective to resume if the actual competing
    // selector returned no target on this very observation.
    internal static class ConcurrentObjectives {
        internal const int Unexamined=-2;
        // Untouched for other controller roles. The paired diagnostic can still
        // reproduce both choices. Normal private campaigns need no experiment flag.
        internal static bool RequireOpponent(bool native,bool recording,bool eligibleTrial){
            return recording?eligibleTrial:native;
        }
        internal static bool YieldsToCombat(bool waitForPresence,int selected){
            if(selected< -1)throw new ArgumentException("Combat selector was not evaluated");
            return waitForPresence||selected>=0;
        }
    }
}
