using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;

namespace SkulGym {
    // Only self-amplification tradeoffs. A damage type alone is not sufficient
    // evidence of a risk. The same accessory can be useful with a different team.
    internal static class Exchange {
        internal struct Effect {
            internal float gain,exposure;
            internal int attribute;
        }
        static readonly Regex html=new Regex(@"<[^>]*>");
        static readonly Regex incoming=new Regex(@"damage (?:you (?:take|receive)|taken|received)|(?:taken|received|incoming) damage|(?:承受|所受|受到|遭受|被击|被打).{0,6}(?:伤害|傷害)|받는.{0,5}(?:피해|데미지)");
        static readonly Regex given=new Regex(@"(?:dealt|deal|inflict|outgoing)|造成|给予|給予|施加|对敌|공격|입히는|주는");
        static readonly Regex victim=new Regex(@"(?:target|enemy|enemies|foe).{0,16}(?:take|receive)|(?:敌人|敌方|目标|敵人|目標).{0,4}(?:受到|承受|所受)|적이 받는");
        static readonly Regex physical=new Regex(@"physical|物理|물리");
        static readonly Regex magic=new Regex(@"magic|魔法|魔力伤害|마법");
        static readonly Regex doubleAmount=new Regex(@"doubl|(?:2(?:[.,]0)?|二|两|兩)\s*(?:倍|배|times)");
        static readonly Regex decreasing=new Regex(@"decreas|reduc|resist|less damage|(?:减少|降低|下降|减免|減少)|감소");
        static readonly Dictionary<string,Effect> memory=new Dictionary<string,Effect>(StringComparer.Ordinal);
        public static void Clear(){memory.Clear();}
        public static bool Seen(string key){return key!=null&&memory.ContainsKey(key);}
        public static Effect Parse(string description){
            Effect e=new Effect();
            if(String.IsNullOrEmpty(description))return e;
            string text=html.Replace(description.ToLowerInvariant(),"").Replace('\n',' ');
            bool p=physical.IsMatch(text),m=magic.IsMatch(text);
            e.attribute=p==m?0:p?-1:1;
            if(!given.IsMatch(text)||!incoming.IsMatch(text)||victim.IsMatch(text)||decreasing.IsMatch(text))return e;
            if(doubleAmount.IsMatch(text)){e.exposure=1;e.gain=1;}
            return e;
        }
        public static void Record(string key,string description){
            if(!String.IsNullOrEmpty(key)&&!Seen(key))memory.Add(key,Parse(description));
        }
        public static bool Get(string key,out Effect e){
            e=new Effect();return key!=null&&memory.TryGetValue(key,out e)&&e.exposure>0;
        }
        // Compare log output growth and expected loss of available health over
        // the same exposure. The damage mix is based on successful hits.
        public static float Value(Effect e,float magical,float life,float barrier,float pressure){
            float share=e.attribute<0?1-magical:e.attribute>0?magical:1;
            float vulnerable=Math.Max(.15f,Math.Min(1.45f,.36f+pressure*.5f+.67f*(1-life)-barrier));
            return (float)(Math.Log(1+share*e.gain)-Math.Log(1+vulnerable*e.exposure));
        }
    }
    public sealed partial class State {
        public float exchangeValue,measuredPressure;
        public int exchangeHolds;
    }
    internal static partial class Pilot {
        static int withheld,trackedRoom;
        static float lastIn,pressure;
        static void ObservePressure(State s){
            if(s.frame==0){withheld=0;lastIn=0;pressure=.56f;trackedRoom=-1;}
            if(s.enemyCount>0&&!s.blocked&&!s.dialogue&&trackedRoom==s.room&&s.maxHp>0){
                // Exponential moving average of losses per 420 active frames.
                float amount=Math.Min(.6f,Math.Max(0,(s.taken-lastIn)/s.maxHp));
                pressure=Math.Max(0,Math.Min(1.6f,.9975f*pressure+1.05f*amount));
            }
            trackedRoom=s.room;lastIn=s.taken;s.measuredPressure=pressure;s.exchangeHolds=withheld;
        }
        static float Tradeoff(State s,Exchange.Effect e,float mix,bool battle){
            float cap=Math.Max(1,s.maxHp);
            if(battle)ThreatTrace.Trade(s);
            float rate=battle?Math.Max(pressure,Math.Max(s.exposed9,s.expectedStrike)):.65f;
            return Exchange.Value(e,mix,Math.Min(1,s.hp/cap),battle?Math.Min(.36f,s.shield/cap):0,rate);
        }
        static bool CommitEssence(State s){
            Exchange.Effect e;
            if(!Exchange.Get(s.essence,out e))return true;
            float basis=String.IsNullOrEmpty(s.nextSkull)?Magic(s.skull):.5f*(Magic(s.skull)+Magic(s.nextSkull));
            float mix=Performance.Share(s.skull,s.nextSkull,basis);
            s.exchangeValue=Tradeoff(s,e,mix,true);
            if(s.exchangeValue>.025f)return true;
            s.exchangeHolds=++withheld;return false;
        }
        static float ExchangePrice(State s,string name,float mix,float raw){
            Exchange.Effect e;
            if(!Exchange.Get(name,out e))return raw;
            float edge=Tradeoff(s,e,mix,false);
            // The active is optional. A poor exchange leaves the slot and any
            // passive benefit available but should not outrank a usable active.
            return Math.Min(raw+10f,Math.Max(0,edge)*390f);
        }
    }
}
