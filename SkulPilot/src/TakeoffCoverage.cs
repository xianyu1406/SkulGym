namespace SkulGym {
    // This filter affects only the isolated diagnostics writer. Original
    // requests, the 120-step tail and periodic observations remain intact.
    internal sealed class TakeoffCoverage {
        int through = -1, response = -1;

        internal bool Include(int tick,bool requested,int issued) {
            if (requested) through = tick + 120;
            bool jump = (issued & MotionFeedback.Jump) != 0;
            bool record = requested || tick <= through || tick % 120 == 0 ||
                          jump || tick == response;
            response = jump ? tick + 1 : -1;
            return record;
        }
    }
}
