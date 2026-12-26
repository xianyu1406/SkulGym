using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using Characters;
using Level;
using UnityEngine;
using U=UnityEngine.Object;
namespace SkulGym {
  // Development observer; records scene affordances, never sends input.
  internal static class SceneSurvey {
    static int room=-1,tick=-1;
    static string last="";
    static readonly string path=Environment.GetEnvironmentVariable("PILOT_LOG");
    static string Place(Component c){
        if(!c)return "-";
        var pos=c.transform.position;
        return c.name+"@"+pos.x.ToString("F1")+","+pos.y.ToString("F1");
    }
    static string ComponentPath(Transform t){
        string x="";
        for(int k=0;t!=null&&k<5;k++,t=t.parent)x=t.name+"/"+x;
        return x;
    }
    internal static void Read(State s){
        if(!NativeSlot.Enabled||String.IsNullOrEmpty(path)||String.IsNullOrEmpty(s.chapter))return;
        if(s.chapter!="Tutorial"&&!s.chapter.EndsWith("Castle") && !(s.frame<350&&s.room==1))return;
        bool entering=room!=s.room || s.frame==0;
        if(!entering&&s.frame<tick+72)return;
        room=s.room;tick=s.frame;
        try{
            var notes=new List<string>();
            var map=Map.Instance;
            if(map!=null && map.waveContainer!=null){
                var container=map.waveContainer;
                notes.Add("map "+map.type+" group "+container.state+" waves "+container.waves.Length);
                foreach(var part in container.waves)if(part)notes.Add("wave-part "+Place(part)+" "+part.state+" "+part.isActiveAndEnabled);
                if(entering){
                    var text0=new List<string>();
                    foreach(var unit in map.GetComponentsInChildren<MonoBehaviour>(true)){
                        if(!unit)continue;
                        string kind=unit.GetType().Name;
                        if(kind.Contains("Light")||kind.Contains("Shadow")||kind.Contains("Renderer"))continue;
                        text0.Add(kind+" "+unit.isActiveAndEnabled+" "+ComponentPath(unit.transform)+" at "+unit.transform.position.ToString("F1"));
                    }
                    File.WriteAllLines(Path.Combine(path,"scene-"+room+".txt"),text0.Distinct().ToArray());
                }
            }
            foreach(var v in QueryAudit.Of<Tutorials.Tutorial>("SceneSurvey")){
                var a=HarmonyLib.AccessTools.Field(typeof(Tutorials.Tutorial),"_state");
                notes.Add(v.GetType().Name+" "+Place(v)+" "+(a==null?"":a.GetValue(v).ToString()));
            }
            foreach(var wave in QueryAudit.Of<EnemyWave>("SceneSurvey")){
                notes.Add("wave "+Place(wave)+" "+wave.state+" "+wave.remains);
                if(wave.characters!=null)foreach(var ch in wave.characters)if(ch)notes.Add("actor "+Place(ch)+" "+ch.liveAndActive);
            }
            foreach(var a in QueryAudit.Of<InteractiveObject>("SceneSurvey")){
                notes.Add("obj "+a.GetType().Name+" "+Place(a)+" "+a.activated+"/"+a.interactable+"/"+a.popupVisible);
            }
            if(entering||s.chapter=="Tutorial"&&s.frame%720==0){
                var marks=new SortedSet<string>();
                foreach(var c in QueryAudit.Of<Collider2D>("SceneSurvey")){
                    if(!c.enabled || !c.isTrigger)continue;
                    var parent=ComponentPath(c.transform);
                    if(parent.IndexOf("UI",StringComparison.OrdinalIgnoreCase)>=0||parent.Contains("Hitbox"))continue;
                    var behaviours=c.gameObject.GetComponents<MonoBehaviour>();
                    var str=String.Join(",",behaviours.Where(b=>b!=null&&b.enabled).Select(b=>b.GetType().Name).ToArray());
                    if(str.Length>0)marks.Add(parent+" "+c.bounds.center.ToString("F1")+" "+c.bounds.size.ToString("F1")+" "+str);
                }
                File.AppendAllText(Path.Combine(path,"triggers.txt"),s.frame+" "+room+" "+s.chapter+"\n"+String.Join("\n",marks.ToArray())+"\n");
            }
            string text=String.Join(" | ",notes.ToArray());
            if(entering||last!=text||s.frame%2400==0){
                File.AppendAllText(Path.Combine(path,"surface.txt"),s.frame+" "+s.room+" "+s.chapter+" "+s.map+" "+s.footX.ToString("F1")+" "+s.footY.ToString("F1")+" "+s.why+"\n  "+text+"\n");
                last=text;
            }
        }catch(Exception ex){File.AppendAllText(Path.Combine(path,"survey-error.txt"),ex.GetType().Name+" "+ex.Message+"\n");}
    }
  }
}
