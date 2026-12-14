// Current line-of-sight samples only. No room graph, colliders behind the first hit,
// enemy identity, global path or static map access.
using System.Collections.Generic;
using UnityEngine;
namespace SkulGym {
    internal static class Surface {
        public static float[] Scan(Vector2 centre, int terrain, int platforms){
            const int N=96;
            const float reach=11f;
            var points=new List<float>(N*4);
            for(int i=0;i<N;i++){
                float a=i*Mathf.PI*2f/N;
                Vector2 dir=new Vector2(Mathf.Cos(a),Mathf.Sin(a));
                var hit=Physics2D.Raycast(centre,dir,reach,terrain|platforms);
                if(hit.collider==null||hit.distance<0.01f) continue;
                bool passable=(platforms & (1<<hit.collider.gameObject.layer))!=0;
                // +1 standable, -1 ceiling, 0 side, +/-2 one-way surface.
                int kind=(hit.normal.y>.6f?1:(hit.normal.y<-.6f?-1:0));
                if(passable)kind=kind==0?3:2*kind;
                points.Add(i);
                points.Add(Mathf.Round(hit.distance*1000f));
                points.Add(kind);
            }
            return points.ToArray();
        }
    }
}
