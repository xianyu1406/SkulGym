// Read only price labels that are already drawn next to active goods.
// No shop inventory, price functions, private wallet or future stock access.
using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.UI;
using TMPro;

namespace SkulGym {
    internal static class VisibleStock {
        static readonly Regex markup=new Regex("<[^>]{0,90}>");
        static readonly Regex price=new Regex(@"^[^0-9/]{0,6}([1-9][0-9]{1,4})[^0-9/%]{0,5}$");
        static int Number(string text) {
            if(string.IsNullOrEmpty(text)||text.Length>200)return 0;
            string plain=markup.Replace(text,"").Replace(",","").Trim();
            var match=price.Match(plain);
            int p;
            if(!match.Success||!int.TryParse(match.Groups[1].Value,out p))return 0;
            return p;
        }
        static bool Marker(Transform t){
            for(int j=0;t!=null&&j<6;j++,t=t.parent){
                string k=t.name.ToLowerInvariant();
                if(k.Contains("price")||k.Contains("cost")||k.Contains("currency")||
                   k.Contains("goldtext")||k.Contains("pricetag"))return true;
            }
            return false;
        }
        static void Admit(State s, Camera cam, Vector3 world, int amount, int mode, List<int> ids, List<float> pos) {
            Vector3 pt=cam.WorldToViewportPoint(world);
            if(pt.x<0||pt.y<0||pt.x>1||pt.y>1||pt.z<=0||amount<=0||ids.Count>=30)return;
            for(int j=0;j<s.objectNames.Length;j++){
                string n=s.objectNames[j];int p=j*6;
                if(s.objects[p+2]<=0||s.objects[p+3]<=0||s.objects[p+5]>0)continue;
                if(!(n.StartsWith("DroppedGear/")||n.StartsWith("AbilityBuffDisplay/")||n.StartsWith("CollectorReroll/")||n.StartsWith("PurchasablePotion/")))continue;
                float x=s.x+s.objects[p],y=s.y+s.objects[p+1];
                if(Math.Abs(x-world.x)>1.28f||Math.Abs(y-world.y)>3.6f)continue;
                ids.Add(amount);pos.Add(world.x);pos.Add(world.y);pos.Add(mode);return;
            }
        }
        static bool Active(Graphic graphic){
            return graphic!=null && graphic.isActiveAndEnabled && graphic.canvas!=null &&
                graphic.canvas.isActiveAndEnabled && graphic.color.a>.12f &&
                graphic.canvasRenderer.GetInheritedAlpha()>.12f;
        }
        static Vector3 Point(Graphic graphic,Camera cam){
            Vector3 center=graphic.rectTransform.TransformPoint(graphic.rectTransform.rect.center);
            Canvas canvas=graphic.canvas;
            if(canvas.renderMode==RenderMode.WorldSpace)return center;
            Vector2 pt=RectTransformUtility.WorldToScreenPoint(canvas.renderMode==RenderMode.ScreenSpaceOverlay?null:canvas.worldCamera,center);
            return cam.ScreenToWorldPoint(new Vector3(pt.x,pt.y,Mathf.Abs(cam.transform.position.z)));
        }
        // Associate text with a single native popup. Retain short samples
        // only while it is on screen. Item grade and the full inventory UI
        // are deliberately excluded. This channel is for calibration only.
        static void ReadPopup(State s) {
            if(s.frame%4!=0||s.objectNames==null||s.blocked||s.dialogue)return;
            string source=null;
            for(int j=0;j<s.objectNames.Length;j++){
                int p=j*6;
                if(s.objects[p+2]<=0||s.objects[p+3]<=0||s.objects[p+4]<=0)continue;
                if(!s.objectNames[j].StartsWith("DroppedGear/"))continue;
                if(source!=null)return;
                source=s.objectNames[j];
            }
            if(string.IsNullOrEmpty(source))return;
            s.offerPopup=source;
            try{
                var output=new List<string>();
                foreach(var g in UnityEngine.Object.FindObjectsOfType<Graphic>()){
                    if(output.Count>=18)break;
                    if(!Active(g))continue;
                    var tmp=g as TextMeshProUGUI;
                    var legacy=g as Text;
                    if(!tmp&&!legacy)continue;
                    var loc=g.rectTransform.TransformPoint(g.rectTransform.rect.center);
                    var pt=RectTransformUtility.WorldToScreenPoint(g.canvas.renderMode==RenderMode.ScreenSpaceOverlay?null:g.canvas.worldCamera,loc);
                    if(pt.x<0||pt.y<0||pt.x>Screen.width||pt.y>Screen.height)continue;
                    string path="";
                    var p=g.transform;
                    for(int i=0;i<6 && p!=null;i++,p=p.parent)
                        path=p.name.ToLowerInvariant()+"/"+path;
                    if(!path.Contains("popup")&&!path.Contains("tooltip")&&!path.Contains("description")&&!path.Contains("gear"))continue;
                    if(path.Contains("rarity")||path.Contains("inventory")||path.Contains("grade")||path.Contains("hudcontainer")||path.Contains("dialogue"))continue;
                    string text=tmp?tmp.text:legacy.text;
                    if(string.IsNullOrEmpty(text)||text.Length>950)continue;
                    text=markup.Replace(text,"").Replace("\r"," ").Replace("\n"," ").Trim();
                    if(text.Length<2||text.Length>300)continue;
                    string key=g.transform.name;
                    if(key!="Description" && key!="EssenceActiveDesc" && Number(text)>0)continue;
                    output.Add(key.Substring(0,Math.Min(40,key.Length))+"|"+text);
                }
                s.offerText=output.ToArray();
            }catch(Exception){s.offerTextFault=true;}
        }
        internal static void Read(State s) {
            ReadPopup(s);
            if(s.frame%12!=0||s.objectNames==null||s.blocked||s.dialogue)return;
            if(!Array.Exists(s.objectNames,z=>z.StartsWith("CollectorReroll/")))return;
            try{
                var cam=Camera.main;
                if(!cam||!cam.enabled)return;
                var ids=new List<int>();var pos=new List<float>();
                s.priceScan=true;
                foreach(var label in UnityEngine.Object.FindObjectsOfType<TMP_Text>()){
                    if(!label.isActiveAndEnabled||label.color.a<.12f||!Marker(label.transform))continue;
                    int amt=Number(label.text);
                    if(amt<=0)continue;
                    var ui=label as TextMeshProUGUI;
                    if(ui!=null){
                        if(Active(ui))Admit(s,cam,Point(ui,cam),amt,1,ids,pos);
                    }else{
                        var render=label.GetComponent<Renderer>();
                        if(render && render.enabled && (cam.cullingMask & (1<<label.gameObject.layer))!=0)
                            Admit(s,cam,render.bounds.center,amt,2,ids,pos);
                    }
                }
                foreach(var label in UnityEngine.Object.FindObjectsOfType<Text>()){
                    if(Active(label)&&Marker(label.transform))Admit(s,cam,Point(label,cam),Number(label.text),3,ids,pos);
                }
                s.priceAmounts=ids.ToArray();s.pricePoints=pos.ToArray();
            }catch(Exception){s.priceFault=true;}
        }
    }
}
