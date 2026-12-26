using System;
using UnityEngine;
using Characters;
using U=UnityEngine.Object;

namespace SkulGym {
    public sealed partial class State {
        public float[] hitboxes;
        public string[] hitboxLabels;
    }
    // Ground colliders and damage-receiving hitboxes are different for multipart actors.
    internal static class Targets {
        static Target[] hit;
        static int seen=-100,room;
        public static void Observe(State s,Character[] actors){
            bool boss=false;
            for(int j=0;j<actors.Length;j++)if(actors[j].type==Character.Type.Boss || actors[j].type==Character.Type.Trap){boss=true;break;}
            if(!boss)return;
            if(hit==null || s.frame<seen || s.frame-seen>=18 || room!=s.room){
                room=s.room;seen=s.frame;
                hit=QueryAudit.Of<Target>("Targets");
            }
            int n=actors.Length;s.hitboxes=new float[n*4];s.hitboxLabels=new string[n];
            for(int j=0;j<n;j++){
                var foe=actors[j];
                if(foe.type!=Character.Type.Boss && foe.type!=Character.Type.Trap)continue;
                float min=float.MaxValue;
                foreach(var a in hit){
                    if(!a || !a.isActiveAndEnabled || a.character!=foe || !a.collider || !a.collider.enabled)continue;
                    var b=a.collider.bounds;
                    if(b.size.x<.07f||b.size.y<.07f)continue;
                    float dx=Math.Max(0,Math.Abs(s.footX-b.center.x)-b.extents.x);
                    float dy=Math.Max(0,Math.Abs(s.footY+s.bodyHeight*.5f-b.center.y)-b.extents.y);
                    float dist=dx+1.4f*dy;
                    if(dist>=min)continue;
                    min=dist;
                    s.hitboxLabels[j]=a.name;
                    int k=4*j;
                    s.hitboxes[k]=b.min.x;s.hitboxes[k+1]=b.min.y;s.hitboxes[k+2]=b.max.x;s.hitboxes[k+3]=b.max.y;
                }
            }
        }
    }
}
