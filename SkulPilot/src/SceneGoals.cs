using System;
using Level;
using UnityEngine;
using HarmonyLib;
namespace SkulGym {
    public sealed partial class State {
        public int barriers,barrierId,remainingGroups;
        public float barrierX,barrierY,barrierWidth;
    }
    // Translate non-character objectives of active waves into reachable targets.
    // Unlike cosmetic scenery, these keep the exit locked. Read the real collider,
    // including prerequisites that only become active after an encounter ends.
    internal static class SceneGoals {
        static readonly System.Reflection.FieldInfo cage=AccessTools.Field(typeof(CageWave),"_cage");
        public static void Read(State s,Map map){
            if(s.cleared || map.waveContainer==null || map.waveContainer.waves==null)return;
            float best=float.MaxValue;
            foreach(var group in map.waveContainer.waves){
                if(group==null || group.state!=Wave.State.Spawned)continue;
                s.remainingGroups++;
                CageWave enclosure=group as CageWave;
                if(enclosure==null||cage==null)continue;
                var target=cage.GetValue(enclosure) as Cage;
                if(target==null||!target.isActiveAndEnabled)continue;
                var shape=target.collider;
                if(!shape||!shape.enabled||!shape.gameObject.activeInHierarchy)continue;
                Bounds b=shape.bounds;
                float cost=Math.Abs(b.center.x-s.footX)+1.5f*Math.Abs(b.min.y-s.footY);
                s.barriers++;
                if(cost>=best)continue;
                best=cost;s.barrierX=b.center.x;s.barrierY=b.min.y;
                s.barrierWidth=b.extents.x;s.barrierId=target.GetInstanceID();
            }
        }
    }
    internal static partial class Pilot {
        static int barrierSince,trackedBarrier;
        static int ClearBarrier(State s){
            if(s.barriers<1||s.cleared||s.blocked||s.dialogue)return -1;
            if(trackedBarrier!=s.barrierId||barrierSince>t){
                trackedBarrier=s.barrierId;barrierSince=t;nav.Forget();
            }
            float dx=s.barrierX-s.footX,dy=s.barrierY-s.footY;
            float a=Math.Abs(dx);
            if(a>s.barrierWidth+1.1f||dy>1.18f||dy< -2.1f){
                int approach=nav.Go(s,s.barrierX,s.barrierY,true);
                Why="reach remaining objective "+nav.note;return approach;
            }
            int face=Dir(dx,.07f);
            if(face!=0&&face!=(s.facing>0?R:L)){Why="orient toward objective";return face;}
            s.policyAction=Why="break remaining objective";
            if(t-barrierSince>120&&s.skill1Ready&&(priorKey&SkillA)==0)return SkillA;
            int step=a>s.barrierWidth+.45f?face:0;
            return step|Pulse(Attack,6);
        }
    }
}
