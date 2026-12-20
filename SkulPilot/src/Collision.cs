using System;
using System.Collections.Generic;
using UnityEngine;
namespace SkulGym {
    public sealed partial class State {public float[] triggerAxes,sweepAxes;}
    // Keep a broad phase in world coordinates. On long, oblique strips the
    // other two separating axes prevent treating half a room as occupied.
    internal static class Footprint {
        public static void Note(List<float> output,Collider2D area){
            var box=area as BoxCollider2D;
            if(box!=null){
                Vector2 u=box.transform.TransformVector(box.size.x,0,0);
                Vector2 v=box.transform.TransformVector(0,box.size.y,0);
                float a=u.magnitude,b=v.magnitude;
                if(a>.02f&&b>.02f&&Math.Abs(Vector2.Dot(u,v))<.025f*a*b){
                    output.Add(u.x/a);output.Add(u.y/a);output.Add(.5f*a);output.Add(.5f*b);return;
                }
            }
            output.Add(0);output.Add(0);output.Add(0);output.Add(0);
        }
        public static bool Overlap(float[] shape,int index,float dx,float dy,float half,float height){
            int k=4*index;
            if(shape==null||shape.Length<=k+3||shape[k+2]<.001f)return true;
            float x=shape[k],y=shape[k+1],ax=Math.Abs(x),ay=Math.Abs(y);
            return Math.Abs(dx*x+dy*y)<=shape[k+2]+half*ax+height*ay &&
                   Math.Abs(dy*x-dx*y)<=shape[k+3]+half*ay+height*ax;
        }
    }
}
