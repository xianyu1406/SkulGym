using System;
using System.Collections.Generic;
using UnityEngine;
using Characters;
using HarmonyLib;
using Level;
using U=UnityEngine.Object;

namespace SkulGym {
    public sealed partial class State {
        public int flesh,fleshLimit,fleshNeeded,meals;
        public float[] portions;
        public float fleshLife;
    }
    // Read a currently equipped head's active gauge and already dropped, collectible resources.
    internal static class Gauge {
        static readonly Type form=AccessTools.TypeByName("Characters.Abilities.Weapons.Ghoul.GhoulPassive2");
        static readonly System.Reflection.FieldInfo n=AccessTools.Field(form,"_stacks");
        static readonly System.Reflection.FieldInfo needed=AccessTools.Field(form,"_minStack");
        static readonly System.Reflection.FieldInfo full=AccessTools.Field(form,"_maxStack");
        static readonly System.Reflection.FieldInfo pickup=AccessTools.Field(typeof(DroppedGhoulFlesh),"_pickupTrigger");
        static DroppedGhoulFlesh[] bits;
        static int room=-1,seen=-1;
        internal static void Read(State s,Character p){
            if(String.IsNullOrEmpty(s.skull)||s.skull.IndexOf("Ghoul",StringComparison.OrdinalIgnoreCase)<0)return;
            var abilities=p.ability;
            if(abilities!=null)for(int j=0;j<abilities.Count;j++){
                var q=abilities[j];
                if(q==null||q.GetType()!=form)continue;
                s.flesh=(int)n.GetValue(q);s.fleshLimit=(int)full.GetValue(q);s.fleshNeeded=(int)needed.GetValue(q);
                s.fleshLife=q.remainTime;
                break;
            }
            if(s.fleshLimit<=0)return;
            if(bits==null||s.room!=room||s.frame<seen||s.frame-seen>=20){
                bits=QueryAudit.Of<DroppedGhoulFlesh>("Sustain");seen=s.frame;room=s.room;
            }
            List<float> available=null;
            foreach(var a in bits){
                if(!a||!a.isActiveAndEnabled)continue;
                var plate=pickup.GetValue(a) as Collider2D;
                if(!plate||!plate.enabled)continue;
                var b=plate.bounds;
                if(Math.Abs(b.center.x-s.footX)>8||Math.Abs(b.center.y-s.footY)>5)continue;
                if(available==null)available=new List<float>();
                available.AddRange(new[]{b.center.x,b.center.y,b.extents.x,b.extents.y});
            }
            if(available!=null)s.portions=available.ToArray();
        }
    }
    internal static partial class Pilot {
        static float grey,previousHeal;
        static int confirmedMeals,startedGrey;
        static bool CanConvert(State s){
            float available=s.recoverable;
            bool fading=grey>s.gray+.02f || previousHeal>available+.11f;
            if(s.gray>grey+.5f || available>previousHeal+.5f)startedGrey=t;
            if(previousHeal>2 && grey>0 && s.gray<.01f && t-lastMeal<110 && Has(s.skull,"Ghoul"))confirmedMeals++;
            grey=s.gray;previousHeal=available;
            if(s.retaliationTime>0 && s.retaliationDamage>=5 && s.hp>Math.Max(6,s.maxHp*.08f))return false;
            if(s.fleshLimit==0||s.flesh<s.fleshNeeded||available<2||!s.grounded||t-lastMeal<38 || (priorKey&Attack)!=0)return false;
            if(Has(s.motionClip,"Digestion")||s.evasion||s.actionType=="Swap" || s.actionType=="Skill"&&s.motionTime<.7f)return false;
            float deficit=s.maxHp-s.hp;
            if(deficit<1)return false;
            float supply=s.flesh/(float)s.fleshLimit;
            float value=Math.Min(deficit,available);
            float fraction=s.hp/Math.Max(s.maxHp,1);
            // Spending stacks reduces subsequent attacks. Preserve the gauge for a larger
            // heal if still healthy, unless gray health or the stack timer is expiring.
            float target=Math.Max(5,Math.Min(deficit*.68f,s.maxHp*(.046f+.145f*fraction)));
            if(fading || t-startedGrey>112 || s.fleshLife>0&&s.fleshLife<.8f || s.cleared&&!s.combat)target=Math.Min(target,5);
            if(fraction<.26f)target=Math.Min(target,7);
            if(supply>.8f)target*=.78f;
            if(value<target || s.expectedStrike>.6f&&s.dashReady&&fraction>.16f)return false;
            return true;
        }
        static int Gather(State s,int command){
            if(s.retaliationTime>0||s.portions==null||s.portions.Length==0||s.flesh>=s.fleshLimit||!s.grounded||s.blocked||s.dialogue||s.evasion ||
                (command&~(Attack|L|R))!=0 || s.expectedStrike>.35f || s.policyRisk>.09f || s.cleared&&!s.combat)return command;
            if(!(Why.StartsWith("attack ")||Why.StartsWith("commit ")||Why.StartsWith("face ")))return command;
            if(s.motionTime<.53f && s.actionType=="Skill")return command;
            int toward=0;float best=float.MaxValue;
            for(int i=0;i<s.portions.Length;i+=4){
                float dy=s.portions[i+1]-s.footY,dx=s.portions[i]-s.footX;
                if(dy>1.5f || dy<-.22f || Math.Abs(dx)>2.8f || Math.Abs(dx)<.23f)continue;
                var from=nav.Here(s.footX,s.footY,.24f);
                if(from==null||from.Gap(s.portions[i])>.01f||from.harm)continue;
                if(Math.Abs(dx)<best){toward=dx<0?L:R;best=Math.Abs(dx);}
            }
            if(toward==0)return command;
            if((command&Attack)!=0 && (s.facing>0)!=(toward==R))return command;
            if(t%48>=17)return command;
            Why="collect health resource";return (command&Attack)|toward;
        }
    }
}
