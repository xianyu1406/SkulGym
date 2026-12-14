using System;
using System.Linq;
using Characters;
using UnityEngine;

namespace SkulGym {
    // Optional one-shot functional test. No stat/health/position writes, no
    // contact during the ordinary locomotion session. Use one fresh trial per hit.
    internal static class Contact {
        internal static void Measure(Character p,State s) {
            if(p==null || s.difficulty!=-1 || s.chapter!="Chapter1" || s.blocked ||
               s.taken!=0 || s.hp<20 || s.skull!="Skul") return;
            var foe=UnityEngine.Object.FindObjectsOfType<Character>()
                .Where(c=>c!=p && c.health!=null && !c.health.dead && c.isActiveAndEnabled &&
                    c.type!=Character.Type.Player && c.type!=Character.Type.PlayerMinion)
                .OrderBy(c=>((Vector2)c.transform.position-(Vector2)p.transform.position).sqrMagnitude)
                .FirstOrDefault();
            if(foe==null)return;
            s.contactSource=foe.key.ToString();
            s.hpBeforeContact=(float)p.health.currentHealth;
            var hit=new Damage(new Attacker(foe),5d,p.collider.bounds.center,
                 Damage.Attribute.Physical,Damage.AttackType.Melee,Damage.MotionType.Basic,
                 canCritical:false);
            foe.Attack(p,ref hit);
            s.hpAfterContact=(float)p.health.currentHealth;
        }
    }
}
