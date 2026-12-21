using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text.RegularExpressions;
namespace SkulGym {
    // Public item-description effects that are absent from flat stat modifiers.
    // No item names or drop sequences are baked into this detector.
    internal static class Consequences {
        sealed class Observation {
            public float sustain;public int roll;
        }
        static readonly Dictionary<string,Observation> memo=new Dictionary<string,Observation>(StringComparer.Ordinal);
        public static void Clear(){memo.Clear();}
        public static bool Known(string item){return item!=null&&memo.ContainsKey(item);}
        static readonly Regex tag=new Regex(@"<[^>]*>|\{[^}]*\}");
        static readonly Regex level=new Regex(@"([0-9]{1,3}(?:[.,][0-9]+)?)\s*[%％]");
        static readonly Regex maximum=new Regex(@"above|over|exceed|higher|greater|more|least|≥|以上|高于|超过|超出|达到|不低于|大于|이상|초과");
        static readonly Regex life=new Regex(@"(?<![a-z])hp(?![a-z])|health|体力|生命|血量|체력");
        static readonly Regex drain=new Regex(@"drain|gradually (?:lost|decrease)|continuously (?:lost|decrease)|lose.{0,24}(?:second|continuously)|(?:持续|渐渐|一直|不断|逐渐|不停|每秒|缓慢).{0,12}(?:损失|降低|下降|掉落|消耗|减少|流失|扣除|衰减)|(?:减少|降低|下降|损失|流失).{0,6}(?:不断|持续|每秒)|(?:지속|점차).{0,12}(?:감소|잃)");
        static readonly Regex forEnemy=new Regex(@"(?:enemy|enemies|target|opponent).{0,10}(?:hp|health)|(?:目标|敌人|对方|对手).{0,5}(?:生命|体力|血量)|적의 체력");
        public static float SustainedFraction(string text){
            if(String.IsNullOrEmpty(text))return 1;
            var clean=tag.Replace(text.ToLowerInvariant(),"").Replace('\n',' ').Replace('\r',' ');
            if(!drain.IsMatch(clean))return 1;
            foreach(Match hit in level.Matches(clean)){
                int from=Math.Max(0,hit.Index-42);
                string context=clean.Substring(from,Math.Min(clean.Length-from,hit.Index-from+hit.Length+48));
                if(!maximum.IsMatch(context) || !life.IsMatch(context) || forEnemy.IsMatch(context))continue;
                float f;
                if(!float.TryParse(hit.Groups[1].Value.Replace(',','.'),NumberStyles.Float,CultureInfo.InvariantCulture,out f))continue;
                if(f>=10&&f<100)return f*.01f;
            }
            return 1;
        }
        public static void Register(string name,string text,int roll){
            if(name==null||memo.ContainsKey(name))return;
            memo[name]=new Observation{sustain=SustainedFraction(text),roll=roll};
        }
        public static float Fraction(string name){
            Observation r;
            return name!=null&&memo.TryGetValue(name,out r)?r.sustain:1;
        }
        public static int Roll(string name){
            Observation r;
            return name!=null&&memo.TryGetValue(name,out r)?r.roll:0;
        }
        // Approximate the usable health after a long room and one potential
        // regeneration. Account for the increased maximum separately in ItemStats.
        public static float Utility(float fraction,bool extraLife){return UtilityAmount(fraction,extraLife?.60f:0);}
        public static float UtilityAmount(float fraction,float reserve){
            if(fraction>=1)return 0;
            float fractionAfter=(fraction+Math.Min(fraction,reserve))/(1+reserve);
            return (float)(126*Math.Log(Math.Max(.15f,fractionAfter)));
        }
    }
    internal static partial class Pilot {
        static List<string[]> Futures(string[] gear){
            int roll=Consequences.Roll(gear[1]);
            var future=new List<string[]>();
            if(roll==0){future.Add(gear);return future;}
            // Integrate over a reference vocabulary of previously observed
            // inscriptions. The current display is used only for today's kit.
            var allowed=new SortedSet<string>(StringComparer.Ordinal);
            foreach(string record in reference.offers){
                string[] fields=record.Split('\t')[1].Split('|');
                // Keep the support of this version's random roll. Restrict the
                // remaining vocabulary to keywords observed in the available pool.
                for(int i=1;i<=2;i++){
                    int k=Idx(fields[i]);
                    if(k>0&&k!=23&&k!=29&&k!=34&&k!=35)allowed.Add(fields[i]);
                }
            }
            foreach(string a in allowed)foreach(string b in allowed){
                if(roll==1?String.CompareOrdinal(a,b)>=0:a!=b)continue;
                future.Add(new[]{gear[0],gear[1],a,b,gear[4]});
            }
            return future;
        }
    }
}
