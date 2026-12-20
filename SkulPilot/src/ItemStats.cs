using System;
using System.Collections.Generic;
using System.Globalization;
using Characters;
using Characters.Gear.Items;
using Level;

namespace SkulGym {
    // Score the observed stat contributions of a dropped or equipped item against the
    // current player's denominators. No item database or hypothetical equips are required.
    internal static class ItemStats {
        static Dictionary<string,Stat.Value[]> seen=new Dictionary<string,Stat.Value[]>();
        internal static Stat.Value[] Rows(string id){Stat.Value[] row;return id!=null&&seen.TryGetValue(id,out row)?row:null;}
        internal static BuildValue.Context Context(State s,Pilot.Piece[] pieces,float magic){
            return current==s&&baseline!=null?new BuildValue.Context(baseline,pieces,magic):null;
        }
        static int room=-1;
        static Stat baseline;
        static State current;
        internal static void Begin(State s,Character player){
            if(s.room!=room||s.frame==0){seen.Clear();room=s.room;}
            current=s;baseline=player.stat;
            var gear=player.playerComponents.inventory.item.items;
            foreach(var item in gear)if(item!=null)Offer(item);
        }
        static readonly Type randomizer=HarmonyLib.AccessTools.TypeByName("Characters.Gear.Items.KeywordRandomizer");
        internal static void Offer(Item item){
            if(!Consequences.Known(item.name)){
                var modifier=randomizer!=null?item.GetComponent(randomizer):null;
                int roll=modifier==null?0:item.keyword1==item.keyword2?2:1;
                Consequences.Register(item.name,item.description,roll);
            }
            var stat=item.stat;
            if(stat==null||stat.values==null||stat.values.Length==0)return;
            seen[item.name]=stat.values;
        }
        // A partial derivative of log effective health / damage, with saturation relative
        // to the player's current stat. Elemental and timed procs are handled by evidence.
        static double Sensitivity(Stat.Kind k,float m,State s){
            if(k==Stat.Kind.Health)return s.maxHp<200?126:126-53.3333*Pilot.Surplus(s);
            if(k==Stat.Kind.TakingDamage)return -147;
            if(k==Stat.Kind.TakingMagicDamage || k==Stat.Kind.TakingPhysicalDamage)return -61;
            if(k==Stat.Kind.TakingHealAmount)return 65;
            if(k==Stat.Kind.PhysicalAttackDamage)return 98*(1-m);
            if(k==Stat.Kind.MagicAttackDamage)return 98*m;
            if(k==Stat.Kind.AttackDamage)return 104;
            if(k==Stat.Kind.BasicAttackDamage)return 46;
            if(k==Stat.Kind.SkillAttackDamage)return 44;
            if(k==Stat.Kind.AttackSpeed||k==Stat.Kind.CooldownSpeed)return 42;
            if(k==Stat.Kind.SwapCooldownSpeed)return String.IsNullOrEmpty(s.nextSkull)?6:32;
            if(k==Stat.Kind.DashCooldownSpeed)return 51;
            if(k==Stat.Kind.SkillCooldownSpeed || k==Stat.Kind.BasicAttackSpeed || k==Stat.Kind.SkillAttackSpeed)return 28;
            if(k==Stat.Kind.MovementSpeed)return 10;
            if(k==Stat.Kind.EvasionChance)return 128;
            if(k==Stat.Kind.CriticalChance)return 52;
            if(k==Stat.Kind.CriticalDamage)return 17;
            return 0;
        }
        internal static float Value(State s,string name,float magic){
            if(s!=current || baseline==null||name==null)return 0;
            Stat.Value[] rows;if(!seen.TryGetValue(name,out rows))return 0;
            double utility=0;
            foreach(var v in rows){
                if(v==null||v.kindIndex<0||v.kindIndex>=Stat.Kind.count)continue;
                var k=Stat.Kind.values[v.kindIndex];
                if(BuildValue.IsCore(k))continue;
                double w=Sensitivity(k,magic,s);if(w==0)continue;
                double amount=v.value;
                if(Double.IsNaN(amount)||Double.IsInfinity(amount))continue;
                double delta;
                if(v.categoryIndex==Stat.Category.Percent.index)delta=Math.Log(Math.Max(.15,amount));
                else if(v.categoryIndex==Stat.Category.PercentPoint.index)delta=amount/Math.Max(.6,1+baseline.GetPercentPoint(k));
                else if(v.categoryIndex==Stat.Category.Constant.index||v.categoryIndex==Stat.Category.Fixed.index)
                    delta=amount/Math.Max(1,Math.Abs(baseline.GetFinal(k)));
                else continue;
                utility+=w*Math.Max(-.65,Math.Min(.65,delta));
            }
            return (float)Math.Max(-74,Math.Min(74,utility));
        }
        internal static string Describe(State s,string name){
            Stat.Value[] rows;if(s!=current||!seen.TryGetValue(name,out rows))return "";
            var labels=new List<string>();
            foreach(var row in rows){
                if(row==null||row.kindIndex<0||row.kindIndex>=Stat.Kind.count||row.categoryIndex<0||row.categoryIndex>=Stat.Category.count)continue;
                labels.Add(Stat.Kind.values[row.kindIndex].name+"/"+Stat.Category.values[row.categoryIndex].name+"/"+row.value.ToString("G4",CultureInfo.InvariantCulture));
            }
            if(Consequences.Fraction(name)<1)labels.Add("maintained life "+Consequences.Fraction(name).ToString("F2",CultureInfo.InvariantCulture));
            if(Consequences.Roll(name)>0)labels.Add("future inscriptions vary");
            return String.Join(" ",labels.ToArray());
        }
    }
}
