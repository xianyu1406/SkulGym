namespace SkulGym {
    // Observation, opportunity to attempt and actual launch are different stages.
    // A missing transformation-only signal is never an explicit rejection of a
    // normal action. Unknown opportunities can be simulated, not certified.
    internal static class JumpAccess {
        internal enum Evidence {Unknown,Present,Absent}
        internal static Evidence Measured(bool queried,bool buttonPresent){
            return !queried?Evidence.Unknown:buttonPresent?Evidence.Present:Evidence.Absent;
        }
        internal static bool Candidate(Evidence signal,bool grounded,int airLeft,int previous){
            return signal!=Evidence.Absent && (previous&16)==0 && (grounded||airLeft>0);
        }
    }
}
