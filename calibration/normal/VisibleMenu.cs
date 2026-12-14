// Passive, headless-compatible readout of the game's already exposed UI.
// Do not query upcoming offers, hidden menu slots, or input bindings.
using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.EventSystems;
namespace SkulGym {
 internal static class VisibleMenu {
  static int recent;
  static string Limit(string t,int count){return string.IsNullOrEmpty(t)?"":t.Substring(0,Math.Min(t.Length,count));}
  static string PathOf(Transform t){
   string path="";
   for(int j=0;t!=null&&j<6;j++,t=t.parent)
    path=Limit(t.name,42)+(path==""?"":"/"+path);
   return path;
  }
  internal static void Read(State s){
   if(s.frame==0)recent=0;
   if(s.items==null || s.items.Length<9)return;
   if((s.held&2048)!=0)recent=s.frame;
   if(s.frame-recent>430 || (s.frame%5!=0 && !s.blocked))return;
   if(!s.blocked && s.frame-recent>44 || s.blocked && s.frame%3!=0)return;
   try{
    var sys=EventSystem.current;
    if(sys!=null && sys.currentSelectedGameObject!=null && sys.currentSelectedGameObject.activeInHierarchy)
     s.menuFocus=PathOf(sys.currentSelectedGameObject.transform);
    var entries=new List<string>();var points=new List<float>();
    foreach(var g in UnityEngine.Object.FindObjectsOfType<Graphic>()){
     if(!g.isActiveAndEnabled || g.color.a<.045f || g.canvas==null || !g.canvas.isActiveAndEnabled)continue;
     if(g.canvasRenderer.GetInheritedAlpha()<.045f)continue;
     string key=PathOf(g.transform), test=key.ToLowerInvariant();
     bool visibleSlot=test.Contains("/itemselectpopup/navigation/item");
     if(test.Contains("/rarity/")||test.Contains("leftbottom")||test.Contains("hudcontainer"))continue;
     if(!test.Contains("item")&&!test.Contains("swap")&&!test.Contains("inventory")&&!test.Contains("exchange")&&!test.Contains("gear")&&!test.Contains("replace")&&!test.Contains("quintessence"))continue;
     if(!visibleSlot && entries.Count>=80)continue;
     string val="";
     var image=g as Image;
     if(image!=null && image.overrideSprite!=null)val=Limit(image.overrideSprite.name,48);
     var text=g as Text;if(text!=null)val=Limit(text.text,44);
     var label=g as TMPro.TextMeshProUGUI;if(label!=null)val=Limit(label.text,44);
     var center=g.rectTransform.TransformPoint(g.rectTransform.rect.center);
     var screen=RectTransformUtility.WorldToScreenPoint(g.canvas.renderMode==RenderMode.ScreenSpaceOverlay?null:g.canvas.worldCamera,center);
     if(screen.x<0||screen.y<0||screen.x>Screen.width||screen.y>Screen.height)continue;
     entries.Add(key+"|"+val);
     points.Add(screen.x);points.Add(screen.y);
     // Continue scanning for visible inventory slot icons.
    }
    s.menuGraphics=entries.ToArray();s.menuPoints=points.ToArray();
   }catch(Exception){s.menuReadFailure=true;}
  }
 }
}
