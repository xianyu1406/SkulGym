using System;
using System.IO;
namespace SkulGym {
    // Compact online samples for subsequent training, entirely separate from the evaluation trace.
    internal static partial class Pilot {
        static BinaryWriter experience;
        static float[] feat=new float[32];
        internal static void Experience(State s,int input){
            if(String.IsNullOrEmpty(folder)||s.frame%3!=0||s.blocked||s.dialogue||s.hp<=0||s.enemies==null||s.enemyCount<=0||s.projectiles==null||s.enemyMotionClips==null)return;
            if(experience==null)experience=new BinaryWriter(File.Open(Path.Combine(folder,"experience.f32"),FileMode.Create,FileAccess.Write,FileShare.Read));
            Risk.Features(s,feat);
            foreach(float value in feat)experience.Write(value);
            float nearHit=30,dist=15,overlap=0,volley=0;
            if(s.triggers!=null)for(int j=0;j<s.triggers.Length;j+=6){
                var a=s.triggers;
                float x=Math.Max(0,Math.Max(s.footX-a[j+4],a[j+2]-s.footX)-s.halfWidth);
                float y=Math.Max(0,Math.Max(s.footY-a[j+5],a[j+3]-s.footY-s.bodyHeight));
                float gap=x+y;
                if(a[j+1]>=-1&&gap<3){nearHit=Math.Min(nearHit,Math.Max(0,a[j+1]));dist=Math.Min(dist,gap);}
            }
            if(s.sweeps!=null)for(int j=0;j<s.sweeps.Length;j+=5){
                var a=s.sweeps;
                float x=Math.Max(0,Math.Max(s.footX-a[j+2],a[j]-s.footX)-s.halfWidth);
                float y=Math.Max(0,Math.Max(s.footY-a[j+3],a[j+1]-s.footY-s.bodyHeight));
                overlap=Math.Max(overlap,1-Math.Min(1,(x+y)/4));if(x+y<3)volley++;
            }
            experience.Write(1-nearHit/30);experience.Write(1-dist/15);experience.Write(overlap);experience.Write(Math.Min(1,volley/5));
            experience.Write(s.dashReady?1f:0);experience.Write(s.swapReady?1f:0);experience.Write(s.skill1Ready?1f:0);experience.Write(s.skill2Ready?1f:0);
            experience.Write(s.invulnerability?1f:0);experience.Write(s.evasion?1f:0);
            experience.Write(s.hp);experience.Write(s.maxHp);experience.Write(s.shield);experience.Write(s.taken);experience.Write(s.damage);
            experience.Write((float)s.frame);experience.Write((float)s.room);experience.Write((float)input);experience.Write(s.risk);
            experience.Write((float)Chapter(s));experience.Write((float)s.difficulty);
            experience.Write(s.bodyHeight);experience.Write(s.halfWidth);experience.Write(s.recoverable);
        }
    }
}
