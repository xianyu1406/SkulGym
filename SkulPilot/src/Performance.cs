using System;
using System.Collections.Generic;
using Characters;
namespace SkulGym {
    public sealed partial class State {
        public float physicalDealt,magicDealt,otherDealt,measuredMagic,activeThroughput,otherThroughput,physicalScale,magicScale;
    }
    // Online estimates over the current run. Use confirmed outgoing hits, never edit the damage packet.
    // Delayed projectiles are assigned to the active loadout at impact. Shrink small samples toward the prior.
    internal static class Performance {
        internal class Sample {
            internal double physical,magic,rest;
            internal int opportunities;
            internal double output {get{return physical+magic+rest;}}
            internal float Rate(){return (float)((output+550)/(opportunities+400)*60);}
        }
        static Dictionary<string,Sample> observations=new Dictionary<string,Sample>();
        static int frame=-1;
        static double phys,magic,other;
        static Sample Find(string name){
            if(String.IsNullOrEmpty(name))return null;
            Sample s;
            if(!observations.TryGetValue(name,out s)){s=new Sample();observations.Add(name,s);}
            return s;
        }
        internal static void Clear(){ChannelHistory.Reset();observations.Clear();frame=-1;phys=magic=other=0;}
        internal static void Hit(Character target,Damage d,double value,bool result){
            if(!(value>0)||value>200000||target==null||target.type==Character.Type.Player||target.type==Character.Type.PlayerMinion||target.type==Character.Type.Dummy)return;
            var actor=d.attacker.character;
            if(actor==null||actor.type!=Character.Type.Player||actor.playerComponents==null)return;
            var weapon=actor.playerComponents.inventory.weapon.current;
            if(!weapon)return;
            var a=Find(weapon.name);if(a==null)return;
            var maximum=target.health.maximumHealth;
            double amount=Math.Min(value,Math.Max(maximum,1));
            ChannelHistory.Hit(d,amount);
            if(d.attribute==Damage.Attribute.Physical){a.physical+=amount;phys+=amount;}
            else if(d.attribute==Damage.Attribute.Magic){a.magic+=amount;magic+=amount;}
            else {a.rest+=amount;other+=amount;}
            if(Walk.ActionOutcome.Enabled)Walk.ActionOutcome.Credit(target.GetInstanceID(),amount,CountedTotal);
            if(GroundSurvey.Active&&Walk.ActionOutcome.Enabled)
                GroundSurvey.Credit(d,Walk.ActionOutcome.PreviousTick,-1,target.GetInstanceID(),false,result,value,amount);
            if(Walk.ReleaseStudy.Active&&Walk.ActionOutcome.Enabled)
                Walk.ReleaseStudy.Credit(Walk.ActionOutcome.PreviousTick,target.GetInstanceID(),value,amount,target.health.currentHealth,maximum);
            if(Walk.JointStudy.Active)Walk.JointStudy.Impact(target.GetInstanceID(),amount);
        }
        internal static double CountedTotal{get{return phys+magic+other;}}
        internal static void Read(State s,Character p){
            var now=Find(s.skull);var alt=Find(s.nextSkull);
            if(now!=null && !s.blocked && s.frame!=frame){
                for(int i=0;i<s.enemyCount;i++){
                    int k=13*i;
                    if(s.enemies[k+4]<.1f||s.enemies[k+7]>4||s.enemies[k+12]>0)continue;
                    if(Math.Abs(s.enemies[k])<=5.0f+.5f*s.enemies[k+8]&&Math.Abs(s.enemies[k+1])<3.2f){
                        now.opportunities++;break;
                    }
                }
            }
            frame=s.frame;
            s.physicalDealt=(float)phys;s.magicDealt=(float)magic;s.otherDealt=(float)other;
            s.measuredMagic=Share(s.skull,s.nextSkull,.5f);
            if(now!=null)s.activeThroughput=now.Rate();
            if(alt!=null)s.otherThroughput=alt.Rate();
            if(p.stat!=null){
                s.physicalScale=(float)p.stat.GetFinal(Stat.Kind.PhysicalAttackDamage);
                s.magicScale=(float)p.stat.GetFinal(Stat.Kind.MagicAttackDamage);
            }
        }
        internal static float Share(string primary,string second,float fallback){
            var a=Find(primary);var b=Find(second);
            double m=(a==null?0:a.magic)+(b==null?0:b.magic),q=(a==null?0:a.physical)+(b==null?0:b.physical);
            return (float)((m+fallback*2000)/(m+q+2000));
        }
        internal static float Value(string name){
            var s=Find(name);
            if(s==null||s.opportunities<100)return 0;
            return (float)(Math.Max(-8,Math.Min(12,(s.Rate()-105)*.085))*Math.Min(1,s.opportunities/1300.0));
        }
    }
}
