using System;
using System.IO;
using System.Collections.Generic;
using System.Reflection;
using System.Globalization;
using Data;
using Level;
using UnityEngine;
using HarmonyLib;
using U=UnityEngine.Object;

namespace SkulGym {
    // Passive post-result instrumentation. No call into scene control, animation,
    // saving or progression. Timing is intentionally outside the benchmark.
    internal static class StoryReceipt {
        static readonly string mode=Environment.GetEnvironmentVariable("LAB_STORY_RETURN")??"";
        static readonly Dictionary<string,int> advances=new Dictionary<string,int>();
        static readonly Dictionary<string,int> finishes=new Dictionary<string,int>();
        static readonly List<string> hooks=new List<string>();
        static readonly string[] owners={
            "CutScenes.Shots.Sequence+Subcomponents","CutScenes.Shots.SequenceInfos",
            "CutScenes.Shots.Sequences.CharacterMoveTo","CutScenes.Shots.Sequences.WaitForTransfom",
            "CutScenes.Shots.Sequences.NextLetterBoxText","CutScenes.Shots.Sequences.NextTalk",
            "CutScenes.Shots.Sequences.RunAction","CutScenes.Shots.Sequences.RunOperationInfos",
            "CutScenes.Shots.Sequences.ShowEndingGameResult","CutScenes.Shots.Sequences.Talk",
            "Runnables.WaitForTime","Runnables.WaitForTriggered","Runnables.NarrateOnLetterBox",
            "Runnables.ShowEndingCredit","Runnables.ShowHardmodeEndingCredit",
            "SkulStories.Narration","SkulStories.NarrationBody","SkulStories.PlayNarration",
            "SkulStories.PlayNormalScene","SkulStories.RunCutSceneSequence","SkulStories.WaitInput",
            "SkulStories.RunOperation","SkulStories.SkulStory","SkulStories.ShowTexts",
            "UI.LetterBoxText","UI.NpcConversation","UI.StoryEndingGuide","EndingCredit.CreditRoll"
        };
        static bool working,continued;
        static int initial,levelAtStart,maximum,entered;
        static StreamWriter log;
        static int count;
        internal static bool Enabled{get{return mode!="";}}
        internal static void Hook(Harmony h){
            if(!Enabled)return;
            if(!AftermathStudy.Enabled||!NativeSlot.Enabled||!Application.isBatchMode||
               SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Null||
               (mode!="normal"&&mode!="natural"))throw new InvalidOperationException("Isolated terminal observation");
            var asm=typeof(LevelManager).Assembly;
            foreach(string owner in owners){
                var type=asm.GetType(owner);
                if(type==null)continue;
                foreach(var nested in type.GetNestedTypes(BindingFlags.NonPublic|BindingFlags.Public)){
                    var method=AccessTools.DeclaredMethod(nested,"MoveNext");
                    if(method==null||method.ReturnType!=typeof(bool)||method.GetParameters().Length!=0)continue;
                    h.Patch(method,null,new HarmonyMethod(typeof(StoryReceipt),"Step"));
                    hooks.Add(nested.FullName);
                }
            }
            if(hooks.Count<5)throw new InvalidOperationException("Missing story observations");
        }
        static void Step(MethodBase __originalMethod,bool __result){
            if(!working)return;
            string key=__originalMethod.DeclaringType.FullName;
            int n;
            var counters=__result?advances:finishes;
            counters.TryGetValue(key,out n);counters[key]=n+1;
        }
        internal static void SetOrigin(bool active,int index,int wins,int level,int highest){
            if(!Enabled)return;
            Close();advances.Clear();finishes.Clear();count=0;
            continued=active;entered=index;initial=wins;levelAtStart=level;maximum=highest;
        }
        internal static bool Fresh(int requested,int frame,int defeat,int chapter,int current,int cleared,bool king){
            return continued&&initial>0&&levelAtStart>=0&&requested==levelAtStart&&current==initial&&
                cleared==maximum&&maximum>=requested&&entered==chapter&&chapter==(int)Chapter.Type.HardmodeChapter6&&
                frame>0&&defeat>0&&defeat<=frame&&king;
        }
        internal static bool AcceptSignal(LevelManager level,int requested,int frame,int defeat){
            if(!Enabled||!NativeSlot.Enabled||String.IsNullOrEmpty(Bridge.WinOrigin)||level==null||
                level.currentChapter==null||level.player==null||level.player.health==null||level.player.health.dead)return false;
            return Fresh(requested,frame,defeat,(int)level.currentChapter.type,GameData.HardmodeProgress.clearedCount,
                GameData.HardmodeProgress.clearedLevel,GameData.HardmodeProgress.instance.demonCastleDefense.emperorCleared);
        }
        internal static void First(){
            if(!Enabled||working)return;
            string root=Environment.GetEnvironmentVariable("PILOT_LOG");
            if(String.IsNullOrEmpty(root)||!Path.IsPathRooted(root))throw new InvalidOperationException("Post-result log");
            log=new StreamWriter(new FileStream(Path.Combine(root,"story.tsv"),FileMode.CreateNew,FileAccess.Write,FileShare.Read),
                new System.Text.UTF8Encoding(false),65536);
            log.WriteLine("tick\tunity\tgroup\tkind\tvalue");
            foreach(var entry in hooks)Row(-1,"hook",entry,"1");
            working=true;
        }
        static string F(float x){return x.ToString("R",CultureInfo.InvariantCulture);}
        static void Row(int t,string group,string kind,string value){
            log.WriteLine(t+"\t"+Time.frameCount+"\t"+group+"\t"+kind.Replace('\t',' ').Replace('\n',' ').Replace('\r',' ')+"\t"+value);
        }
        static string Menu(){
            var system=U.FindObjectOfType<UI.Pause.PauseEventSystem>();
            if(system==null)return "missing";
            var info=AccessTools.Field(system.GetType(),"_events");
            if(info==null)return "unavailable";
            var events=info.GetValue(system) as System.Collections.IEnumerable;
            if(events!=null)foreach(object action in events)if(action!=null)return action.GetType().FullName;
            return "empty";
        }
        static void Record(int t){
            Row(t,"time","scale",F(Time.timeScale));
            Row(t,"time","game",F(Chronometer.global.deltaTime));
            Row(t,"time","engine",F(Time.deltaTime));
            Row(t,"menu",Menu(),"1");
            foreach(var v in advances)Row(t,"advance",v.Key,v.Value.ToString());
            foreach(var v in finishes)Row(t,"finish",v.Key,v.Value.ToString());
            advances.Clear();finishes.Clear();
            if(t==0||t==600||t==2400||t==9000||t==18000){
                var classes=new Dictionary<string,int>();
                foreach(var obj in U.FindObjectsOfType<MonoBehaviour>()){
                    if(obj==null||!obj.isActiveAndEnabled)continue;
                    string type=obj.GetType().FullName;
                    if(!(type.StartsWith("CutScenes.")||type.StartsWith("SkulStories.")||
                        type.StartsWith("UI.")||type.StartsWith("Runnables.")||type.StartsWith("EndingCredit.")))continue;
                    int n;classes.TryGetValue(type,out n);classes[type]=n+1;
                }
                foreach(var v in classes)Row(t,"active",v.Key,v.Value.ToString());
            }
            log.Flush();
        }
        internal static int Sample(int key){
            if(!working)return key;
            int t=count++;
            if(t%300==0)Record(t);
            return mode=="natural"&&key==8192?0:key;
        }
        internal static void Close(){
            if(log!=null){
                if(working){
                    foreach(var v in advances)Row(count,"advance",v.Key,v.Value.ToString());
                    foreach(var v in finishes)Row(count,"finish",v.Key,v.Value.ToString());
                }
                log.Dispose();log=null;
            }
            working=false;
        }
    }
}
