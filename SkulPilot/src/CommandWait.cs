// Wall time of the existing single in-flight input handshake. Never
// adjusts the game clock, decision horizon, frame count or action mask.
using System;
using System.Diagnostics;

namespace SkulGym {
    internal static class CommandWait {
        static long[] stats = new long[7];
        internal static Job Next(Channel c, bool waiting) {
            if (!waiting) return c.Take(0);
            int limit = UnityEngine.Application.isBatchMode ? 1500 : 200;
            long started=Stopwatch.GetTimestamp();
            var command=c.Take(limit);
            long elapsed=Stopwatch.GetTimestamp()-started;
            stats[0]=Stopwatch.Frequency;
            stats[1]++;
            stats[2]+=elapsed;
            stats[3]=Math.Max(stats[3],elapsed);
            if (elapsed>=stats[0]/5) stats[4]++;
            if (command==null) stats[5]++;
            if (elapsed>=stats[0]/20) stats[6]++;
            return command;
        }
        internal static void Attach(State s) {
            if(s.frame==0) {
                Array.Clear(stats,0,stats.Length);
                stats[0]=Stopwatch.Frequency;
                return;
            }
            if(s.frame%512==0 || stats[5]!=0) s.inputWait=stats;
        }
    }
}
