namespace SkulGym {
    public sealed partial class State {
        public int darkDefeatFrame,emperorDefeatFrame;
    }
    internal static partial class Pilot {
        static int darkAt=-1,kingAt=-1;
        internal static int KingFrame {get{return kingAt;}}
        static void Encounter(State s){
            if(s.frame==0){darkAt=kingAt=-1;}
            if(s.difficulty<0||Chapter(s)!=6||s.deaths==null)return;
            foreach(string eventName in s.deaths){
                if(eventName==null)continue;
                if(darkAt<0&&eventName.StartsWith("Boss|DarkSkul2|"))darkAt=s.frame;
                if(kingAt<0&&eventName.StartsWith("Boss|Alexander2_Heart|"))kingAt=s.frame;
            }
        }
    }
}
