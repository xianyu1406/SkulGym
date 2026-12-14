// This guard executes in the isolated Unity client before JSON serialization.
// It protects only the observation. No getter is overridden and no actor,
// animator, animation state, position or game clock is mutated.
namespace SkulGym {
    internal static class MotionClock {
        // Code 0: no motion; 1: measured; 2: NaN; 3: +Infinity; 4: -Infinity.
        // Zero is only a transport slot. Consumers must inspect the code.
        public static float Read(float phase, out int quality){
            if(float.IsNaN(phase)){quality=2;return 0f;}
            if(float.IsPositiveInfinity(phase)){quality=3;return 0f;}
            if(float.IsNegativeInfinity(phase)){quality=4;return 0f;}
            quality=1;
            return phase;
        }
    }
}
