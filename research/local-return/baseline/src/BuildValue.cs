using System;
using System.Collections.Generic;
using Characters;
namespace SkulGym {
    // The 12 channel weights are learned from damage the player actually
    // dealt in the current game. Proc damage and active effects may change
    // independently; forecasts are deltas, never input into a damage packet.
    internal static class ChannelHistory {
        static readonly double[] bins=new double[12];
        static double weight;
        internal static void Reset(){Array.Clear(bins,0,12);weight=0;}
        internal static void Hit(Damage d,double value){
            if(value<=0||d.attribute==Damage.Attribute.Fixed||d.attackType==Damage.AttackType.None)return;
            int i=d.attribute==Damage.Attribute.Magic?6:0;
            i+=d.motionType==Damage.MotionType.Basic?0:d.motionType==Damage.MotionType.Skill?2:4;
            if(d.attackType==Damage.AttackType.Projectile)i++;
            double retention=Math.Max(.57,Math.Exp(-value/23000.0));
            weight=weight*retention+value;
            for(int j=0;j<12;j++)bins[j]*=retention;
            bins[i]+=value;
        }
        internal static double[] Current{get{return bins;}}
        internal static double AttackShare {
            get{return (.38*1200+bins[0]+bins[1]+bins[6]+bins[7])/(1200+weight);}
        }
    }
    internal static class BuildValue {
        static readonly Stat.Kind[] core={Stat.Kind.PhysicalAttackDamage,Stat.Kind.MagicAttackDamage,Stat.Kind.BasicAttackDamage,
            Stat.Kind.SkillAttackDamage,Stat.Kind.ProjectileAttackDamage,Stat.Kind.AttackDamage};
        public static bool IsCore(Stat.Kind k){return Array.IndexOf(core,k)>=0||k==Stat.Kind.AttackSpeed;}
        internal sealed class Context {
            readonly StatLine[] initial=new StatLine[7],scratch=new StatLine[7];
            readonly double[] old=new double[7],forecast=new double[7];
            readonly string[] originals=new string[9];
            readonly double m;
            internal Context(Stat stat,Pilot.Piece[] equipped,float mixture){
                m=mixture;
                for(int j=0;j<9;j++)originals[j]=equipped[j]==null?null:equipped[j].name;
                for(int i=0;i<7;i++){
                    var k=i<6?core[i]:Stat.Kind.AttackSpeed;
                    old[i]=Math.Max(.001,stat.GetFinal(k));
                    initial[i]=new StatLine{form=(int)k.valueForm,constant=stat.GetConstant(k),fixedAmount=stat.GetFixed(k),
                        point=stat.GetPercentPoint(k),product=stat.GetPercent(k)};
                }
            }
            // Only stat rows visible on the current offer and the player's
            // equipped items are used. Unknown future offers retain their prior.
            bool Modify(string id,int polarity){
                Stat.Value[] rows=ItemStats.Rows(id);
                if(rows==null)return false;
                bool changed=false;
                foreach(var row in rows){
                    if(row==null||row.kindIndex<0||row.kindIndex>=Stat.Kind.count)continue;
                    var k=Stat.Kind.values[row.kindIndex];
                    int index=k==Stat.Kind.AttackSpeed?6:Array.IndexOf(core,k);
                    if(index<0)continue;
                    int cat=row.categoryIndex;
                    if(scratch[index].Change(cat==Stat.Category.Constant.index?0:cat==Stat.Category.Fixed.index?1:
                         cat==Stat.Category.Percent.index?2:cat==Stat.Category.PercentPoint.index?3:-1,row.value,polarity))changed=true;
                }
                return changed;
            }
            internal float Delta(Pilot.Piece[] next){
                bool start=false,changed=false;
                for(int i=0;i<9;i++){
                    string after=next[i]==null?null:next[i].name;
                    if(after==originals[i])continue;
                    if(!start){Array.Copy(initial,scratch,7);start=true;}
                    if(originals[i]!=null)changed|=Modify(originals[i],-1);
                    if(after!=null)changed|=Modify(after,1);
                }
                if(!changed)return 0;
                for(int i=0;i<7;i++){
                    double baseline=initial[i].Final(),change=scratch[i].Final();
                    // Account for effects which override the final stat.
                    forecast[i]=baseline>.001 && Math.Abs(baseline-old[i])<.0003*Math.Max(1,old[i])?
                        Math.Max(.01,change):old[i];
                }
                double power=EffectMath.Relative(old,forecast,ChannelHistory.Current,m);
                double rhythm=EffectMath.Speed(forecast[6])/Math.Max(.01,EffectMath.Speed(old[6]));
                double value=105*Math.Log(power)+72*ChannelHistory.AttackShare*Math.Log(rhythm);
                return Double.IsNaN(value)||Double.IsInfinity(value)?0:(float)Math.Min(98,Math.Max(-98,value));
            }
        }
    }
}
