using System;

namespace SkulGym {
    // A live purchase and a candidate from a not-yet-observed shelf must
    // refer to the same occupied slot. Keep the original live transaction cost.
    internal static class PurchaseCost {
        internal static float Replacement(bool occupied) {
            return occupied ? 4f : 0f;
        }
        internal static float Threshold(bool occupied,float spending) {
            return Replacement(occupied)+spending;
        }
        internal static float KnownOffer(bool occupied,float gain,float spending) {
            // Preserve the legacy arithmetic order for full inventories.
            return Math.Max(0f,gain-Replacement(occupied)-spending);
        }
    }
}
