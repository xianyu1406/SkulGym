using System;
using System.IO;
using System.Globalization;
using UnityEngine;
using Level;
using Data;
using Characters;
using Characters.Controllers;
using U=UnityEngine.Object;

namespace SkulGym {
    // Only read state and submit ordinary key masks through the existing bridge.
    internal static class AftermathStudy {
        static readonly string mode=Environment.GetEnvironmentVariable("LAB_AFTERMATH")??"";
        static int mapAtResult,events,exits,count,first,focus,offered,mapSeen,seenUI;
        static readonly AftermathInput input=new AftermathInput();
        static StreamWriter trace;
        internal static bool Enabled {get{return mode!="";}}
        internal static void Start(){
            if(!Enabled)return;
            if(!NativeSlot.Enabled||!Application.isBatchMode||
              SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Null||
              (mode!="observe"&&mode!="follow"))throw new InvalidOperationException("Isolated aftermath trial only");
            input.Reset();Close();count=events=exits=mapAtResult=focus=offered=mapSeen=seenUI=0;first=-1;
        }
        internal static void Close(){
            if(trace!=null){trace.Dispose();trace=null;}
        }
        internal static void Ending(LevelManager level){
            if(!Enabled)return;
            if(events++!=0)return;
            first=Time.frameCount;
            var map=level.currentChapter==null?null:level.currentChapter.map;
            mapAtResult=map==null?0:map.GetInstanceID();
        }
        internal static void OutTrack(){if(Enabled&&events>0)exits++;}
        static void Open(){
            if(trace!=null)return;
            var folder=Environment.GetEnvironmentVariable("PILOT_LOG");
            if(String.IsNullOrEmpty(folder)||!Path.IsPathRooted(folder))throw new InvalidOperationException("Observation folder");
            trace=new StreamWriter(new FileStream(Path.Combine(folder,"return.tsv"),FileMode.CreateNew,
               FileAccess.Write,FileShare.Read),new System.Text.UTF8Encoding(false),65536);
            trace.WriteLine("mode\ttick\tunity\tsince\tending\tout\troom\thome\tsave\tprevious\tmap\tname\tx\ty\tleft\tright\twidth\tdt\tblocked\tdialogue\tui\titems\tfocus\theld\tsample\tbinding\tdefault\tadvice\tkey\towns");
        }
        static string Num(float value){return value.ToString("R",CultureInfo.InvariantCulture);}
        static int Bit(bool flag){return flag?1:0;}
        static string Label(string value){return (value??"").Replace('\t',' ').Replace('\n',' ').Replace('\r',' ');}
        static int Panels(){
            int code=0;
            var roll=U.FindObjectOfType<EndingCredit.CreditRoll>();
            var result=U.FindObjectOfType<UI.GameResult>();
            var end=U.FindObjectOfType<UI.EndingGameResult>();
            if(roll!=null&&roll.isActiveAndEnabled&&roll.active)code|=1;
            if(result!=null&&result.isActiveAndEnabled)code|=2;
            if(end!=null&&end.isActiveAndEnabled)code|=4;
            return code;
        }
        internal static int Pick(LevelManager level,int room,bool home,int original){
            if(!Enabled||events==0)return original;
            Open();
            int t=count++;
            var ch=level==null?null:level.currentChapter;
            var map=ch==null?null:ch.map;
            int id=map==null?0:map.GetInstanceID();
            var p=level==null?null:level.player;
            var pos=p==null?Vector3.zero:p.transform.position;
            var bounds=map==null?new Bounds():map.bounds;
            float wide=p==null||p.collider==null?0:p.collider.bounds.size.x;
            bool block=PlayerInput.blocked.value,talk=UI.Dialogue.anyDialogueOpened;
            bool changed=events>0&&exits>0&&mapAtResult!=0&&id!=0&&id!=mapAtResult;
            if(id!=mapSeen||t%12==0){
                mapSeen=id;offered=focus=0;seenUI=Panels();
                if(changed&&!home&&p!=null&&!block&&!talk){
                    var interaction=p.GetComponentInChildren<CharacterInteraction>();
                    foreach(var obj in U.FindObjectsOfType<InteractiveObject>()){
                        if(obj==null||!obj.isActiveAndEnabled||!obj.activated||!obj.interactable)continue;
                        offered++;
                        if(interaction!=null&&interaction.IsInteracting(obj))focus=obj.GetInstanceID();
                    }
                }
            }
            bool owns=changed&&!home&&!block&&!talk&&seenUI==0&&p!=null&&p.isActiveAndEnabled&&
                      p.collider!=null&&p.collider.enabled&&wide>0&&Time.timeScale>0;
            int advice=input.Choose(t,id,changed,owns,original,Bridge.held,bounds.min.x,bounds.max.x,
               pos.x,wide,Time.deltaTime,focus!=0);
            int result=mode=="follow"?advice:original;
            trace.WriteLine(mode+"\t"+t+"\t"+Time.frameCount+"\t"+(Time.frameCount-first)+"\t"+events+"\t"+exits+"\t"+
                 room+"\t"+Bit(home)+"\t"+Bit(GameData.Save.instance.hasSave)+"\t"+mapAtResult+"\t"+id+"\t"+
                 Label(map==null?"":map.name)+"\t"+Num(pos.x)+"\t"+Num(pos.y)+"\t"+Num(bounds.min.x)+"\t"+Num(bounds.max.x)+
                 "\t"+Num(wide)+"\t"+Num(Time.deltaTime)+"\t"+Bit(block)+"\t"+Bit(talk)+"\t"+seenUI+"\t"+offered+"\t"+
                 focus+"\t"+Bridge.held+"\t"+Bridge.sampled+"\t"+Bridge.bindFrame+"\t"+original+"\t"+advice+"\t"+result+"\t"+Bit(owns));
            if(t%600==599)trace.Flush();
            return result;
        }
    }
}
