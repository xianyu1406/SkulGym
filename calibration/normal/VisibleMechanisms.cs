// Local, read-only observations of visible room devices. No collider casts
// against concealed hazard volumes and no internal timers or future paths.
// A label is for verification; policy receives just a generic class and bounds.
using System;
using System.Collections.Generic;
using UnityEngine;
namespace SkulGym{
 [Serializable] public struct SurfaceMark{
  public int id;
  public string role,label;
  public float left,right,bottom,top;
 }
 internal static class VisibleMechanisms{
  static int lastRoom=-1,lastTick=-500;
  static List<SpriteRenderer> renderers=new List<SpriteRenderer>();
  static string Classify(string text){
   if(text.Contains("flameflower")||text.Contains("archerstatue")||text.Contains("lionstatue"))return "emitter";
   if(text.Contains("thorn")||text.Contains("spike")||text.Contains("bramble")||text.Contains("prickle")||text.Contains("briar"))return "points";
   if(text.Contains("spring")||text.Contains("bounce")||text.Contains("jumppad")||text.Contains("trampol")||text.Contains("jumpblock")||text.Contains("jumpplatform"))return "spring";
   if(text.Contains("fume")||text.Contains("cloud")||text.Contains("poison")||text.Contains("vapor")||text.Contains("steam")||text.Contains("gas")||text.Contains("spore")||text.Contains("mist"))return "cloud";
   if(text.Contains("saw")||text.Contains("wheel")||text.Contains("blade"))return "rotating";
   if(text.Contains("movingplatform")||text.Contains("movingfloor")||text.Contains("lift")||text.Contains("conveyor")||text.Contains("elevator")||text.Contains("moving_platform"))return "transport";
   if(text.Contains("laser")||text.Contains("beam")||text.Contains("lightning"))return "beam";
   if(text.Contains("trap")||text.Contains("hazard")||text.Contains("firefloor"))return "trap";
   if(text.Contains("switch")||text.Contains("lever")||text.Contains("cage")||text.Contains("interact"))return "switch";
   return "";
  }
  static string Cut(string input){return String.IsNullOrEmpty(input)?"":input.Substring(0,Math.Min(input.Length,45));}
  static SurfaceMark[] Collect(State s){
   if(s.room<=0||s.frame%4!=0)return null;
   bool scan=s.room!=lastRoom || s.frame<lastTick || s.frame-lastTick>=60;
   if(scan){
    lastTick=s.frame;lastRoom=s.room;renderers.Clear();
    foreach(var v in UnityEngine.Object.FindObjectsOfType<SpriteRenderer>()){
      if(!v)continue;
      var carrier=v.GetComponentInParent<Characters.Character>();
      if(carrier!=null && (carrier.GetInstanceID()==s.playerId || Array.IndexOf(s.enemyIds,carrier.GetInstanceID())>=0))continue;
      renderers.Add(v);
    }
   }
   var list=new List<SurfaceMark>();
   int extra=0;var camera=Camera.main;
   foreach(var v in renderers){
     if(!v||!v.enabled||!v.gameObject.activeInHierarchy||v.color.a<.1f||!v.sprite)continue;
     if(Application.isBatchMode){
       if(!camera || !camera.enabled || (camera.cullingMask&(1<<v.gameObject.layer))==0)continue;
     }else if(!v.isVisible)continue;
     Bounds b=v.bounds;
     if(b.size.x<.15f || b.size.y<.1f || b.size.x>15.5f || b.size.y>13.5f)continue;
     if(Math.Abs(b.center.x-s.footX)>11.8f || Math.Abs(b.center.y-s.footY)>7.1f)continue;
     if(camera!=null){
       var pos=camera.WorldToViewportPoint(b.center);
       if(pos.z<=0||pos.x<0||pos.x>1||pos.y<0||pos.y>1)continue;
     }
     string spr=Cut(v.sprite.name),name=Cut(v.gameObject.name);
     var owner=v.transform.parent;
     string identity=(name+" "+spr+" "+(owner?Cut(owner.name):"")).ToLowerInvariant();
     string role=Classify(identity.Replace("alchemist",""));
     if(role=="" && (identity.Contains("particle")||identity.Contains("effectpool")||identity.Contains("gates")||identity.Contains("currency")||identity.Contains("footshadow")))continue;
     if(role=="" && identity.Contains("mushroom"))continue;
     if(role=="" && v.GetComponentInParent<Characters.Character>()!=null)role="environment";
     if(role==""){
       if(s.frame%20!=0 || extra>=26 || Math.Abs(b.center.x-s.footX)>5f || Math.Abs(b.center.y-s.footY)>4.6f)continue;
       role="sample";extra++;
     }
     var m=new SurfaceMark();
     m.role=role;m.id=v.GetInstanceID();m.label=name+"/"+spr;
     m.left=b.min.x;m.right=b.max.x;m.bottom=b.min.y;m.top=b.max.y;
     list.Add(m);
     if(list.Count>=46)break;
   }
   return list.ToArray();
  }
  internal static void Read(State s){
    try{
      var rows=Collect(s);
      if(rows==null)return;
      s.mechanismSeen=renderers.Count;
      s.mechanismIds=new int[rows.Length];
      s.mechanismLabels=new string[rows.Length];s.mechanismRoles=new string[rows.Length];
      s.mechanismBoxes=new float[rows.Length*4];
      for(int i=0;i<rows.Length;i++){
        var m=rows[i];s.mechanismIds[i]=m.id;s.mechanismLabels[i]=m.label;s.mechanismRoles[i]=m.role;
        s.mechanismBoxes[4*i]=m.left;s.mechanismBoxes[4*i+1]=m.right;
        s.mechanismBoxes[4*i+2]=m.bottom;s.mechanismBoxes[4*i+3]=m.top;
      }
    }
    catch(Exception){s.mechanismReadFailed=true;}
  }
 }
}
