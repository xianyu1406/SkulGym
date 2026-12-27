using System;
using System.IO;
using System.Reflection;
using System.Collections.Generic;
using System.Linq;
using Data;
using GameResources;
using Hardmode.Darktech;
using Level;
using Level.Npc;
using Platforms;
using Platforms.Steam;
using HarmonyLib;
using UnityEngine;

namespace SkulGym {
    [Serializable]
    public sealed class CampaignView {
        public int schema=1,highestMirror,mirrorWins,selectedMirror,defeats,rescued,availableFlags,activeFlags,hiddenLevel,clues;
        public bool continued,tutorial,normalEnding,mirrorMode,rookie,hiddenDoor,hiddenEncountered,emperor,emperorEnding,hasPackInRun;
        public int health,chapterIndex,stageIndex,pathIndex,nodeIndex,darkQuartz,gold,bones,heartQuartz;
        public string first,second,essence,kind;
        public string[] unlocked,missing,unavailable,rescuedNames,tech,activeTech;
        public int[] witch;
    }
    // Import only a staged copy through the game's reader. No game key or
    // platform credentials enter this bridge. Ordinary Steam saves stay blocked.
    internal static class NativeSlot {
        static string mode=Environment.GetEnvironmentVariable("PILOT_NATIVE");
        static string root;
        static SaveFileModel current;
        static SteamSaveSystem writer;
        static string destination;
        static bool writing;
        internal static bool Enabled {get{return !String.IsNullOrEmpty(mode);}}
        static string Room(){
            var log=Environment.GetEnvironmentVariable("PILOT_LOG");
            if(!Enabled||String.IsNullOrEmpty(log)||!Path.IsPathRooted(log))throw new InvalidOperationException("No private save area");
            string folder=Path.GetFullPath(Path.Combine(log,"native-slot"));
            if(!Directory.Exists(folder)||!File.Exists(Path.Combine(folder,".pilot-private")))throw new IOException("Private slot was not initialized");
            for(var at=new DirectoryInfo(folder);at!=null;at=at.Parent)
                if((at.Attributes&FileAttributes.ReparsePoint)!=0)throw new IOException("Unexpected linked directory");
            if(root!=null&&!String.Equals(folder,root,StringComparison.OrdinalIgnoreCase))throw new IOException("Private slot changed");
            return root=folder;
        }
        static SaveFileModel ReadCopy(SteamSaveSystem reader,string file){
            if(Path.GetDirectoryName(file)!=Room()||!File.Exists(file)||(File.GetAttributes(file)&FileAttributes.ReparsePoint)!=0)
                throw new IOException("No private source");
            object[] args={file,null};
            bool valid=(bool)AccessTools.Method(typeof(SteamSaveSystem),"TryGetFileModelFrom").Invoke(reader,args);
            var result=args[1] as SaveFileModel;
            if(!valid||result==null)throw new InvalidDataException("The game's native reader rejected the copy");
            return result;
        }
        internal static SaveFileModel Open(SteamSaveSystem sys) {
            if(mode!="copy" && mode!="blank")throw new InvalidOperationException("Unsupported private save mode");
            if(current!=null)return current;
            string src=Path.Combine(Room(),"source.dat");
            if(mode=="blank"&&File.Exists(src))throw new IOException("A source cannot be silently replaced");
            current=mode=="copy"?ReadCopy(sys,src):new SaveFileModel();
            return current;
        }
        internal static void Synchronize(SteamPlatform platform) {
            if(Enabled && current!=null && platform!=null && platform.data!=null)current=platform.data;
        }
        static object ReadField(object target,string name){return AccessTools.Field(typeof(SteamSaveSystem),name).GetValue(target);}
        internal static bool Approve(SteamSaveSystem target) {
            if(!Enabled||!writing||target==null||!System.Object.ReferenceEquals(writer,target))return false;
            if(Path.GetDirectoryName(destination)!=Room())return false;
            return (string)ReadField(target,"_saveFileName")=="checkpoint.dat"&&
                   (string)ReadField(target,"_saveFilePath")==destination&&
                   (string)ReadField(target,"_tempFilePath")==destination+".tmp"&&
                   (string)ReadField(target,"_backupFilePath")==destination+".bak";
        }
        internal static void Export() {
            if(!Enabled||current==null||writing)throw new InvalidOperationException("No native model");
            destination=Path.Combine(Room(),"checkpoint.dat");
            foreach(var candidate in new[]{destination,destination+".bak",destination+".tmp"})
                if(File.Exists(candidate)||Directory.Exists(candidate))throw new IOException("Checkpoint already exists");
            writer=new SteamSaveSystem();
            foreach(var entry in new Dictionary<string,string>{{"_saveFileName","checkpoint.dat"},{"_saveFilePath",destination},
                        {"_tempFilePath",destination+".tmp"},{"_backupFilePath",destination+".bak"}})
                AccessTools.Field(typeof(SteamSaveSystem),entry.Key).SetValue(writer,entry.Value);
            try{
                writing=true;
                if(!Approve(writer))throw new IOException("Output isolation not verified");
                writer.Save(current);
                writing=false;
                var roundtrip=ReadCopy(writer,destination);
                if(roundtrip==null)throw new InvalidDataException("Cannot reopen native snapshot");
            }finally{writing=false;writer=null;destination=null;}
        }
        internal static CampaignView Observe() {
            if(!Enabled||current==null)throw new InvalidOperationException("Native import required");
            var s=new CampaignView();s.kind=mode;
            var save=GameData.Save.instance;
            s.continued=save.hasSave;
            s.tutorial=GameData.Generic.tutorial.isPlayed();s.normalEnding=GameData.Generic.normalEnding;
            s.highestMirror=GameData.HardmodeProgress.clearedLevel;s.mirrorWins=GameData.HardmodeProgress.clearedCount;
            s.selectedMirror=GameData.HardmodeProgress.hardmodeLevel;s.mirrorMode=GameData.HardmodeProgress.hardmode;
            s.rookie=GameData.Settings.easyMode;
            s.defeats=GameData.Progress.deaths;
            s.darkQuartz=GameData.Currency.darkQuartz.balance;s.gold=GameData.Currency.gold.balance;
            s.bones=GameData.Currency.bone.balance;s.heartQuartz=GameData.Currency.heartQuartz.balance;
            var w=GameData.Progress.witch;
            s.witch=new int[12];for(int i=0;i<4;i++){s.witch[i]=w.skull[i].value;s.witch[i+4]=w.body[i].value;s.witch[i+8]=w.soul[i].value;}
            if(s.continued){
                s.health=save.health;s.chapterIndex=save.chapterIndex;s.stageIndex=save.stageIndex;
                s.pathIndex=save.pathIndex;s.nodeIndex=save.nodeIndex;s.hasPackInRun=save.dlcMythologyPackUsed;
                s.first=save.currentWeapon;s.second=save.nextWeapon;s.essence=save.essence;
            }
            var party=new List<string>();
            for(int n=1;n<=4;n++)if(GameData.Progress.GetRescued((NpcType)n)){
                s.rescued|=1<<(n-1);party.Add(((NpcType)n).ToString());
            }
            s.rescuedNames=party.ToArray();
            var unlocked=new List<string>();var powered=new List<string>();
            foreach(var t in GameData.HardmodeProgress.unlocked)if(t.Value.value){
                unlocked.Add(t.Key.ToString());s.availableFlags|=1<<(int)t.Key;
            }
            foreach(var t in GameData.HardmodeProgress.activated)if(t.Value.value){
                powered.Add(t.Key.ToString());s.activeFlags|=1<<(int)t.Key;
            }
            s.tech=unlocked.ToArray();s.activeTech=powered.ToArray();
            var defense=GameData.HardmodeProgress.instance.demonCastleDefense;
            for(int i=0;i<6;i++)if(defense.GetHiddenBossClues((Hardmode.DCDefense.HiddenBossClues.Type)i))s.clues|=1<<i;
            s.hiddenDoor=defense.openedHiddenBossDoor;s.hiddenEncountered=defense.encounteredHiddenBoss;
            s.hiddenLevel=defense.hiddenBossClearedLevel;s.emperor=defense.emperorCleared;
            // The active fight flag is cleared on ordinary return. Observe
            // the separately persisted ending in the game's own progression.
            s.emperorEnding=GameData.Progress.cutscene.GetData(CutScenes.Key.emperor);
            var all=new List<GearReference>();var db=GearResource.instance;
            if(db==null)throw new InvalidOperationException("Game's item database not ready");
            all.AddRange(db.weapons);all.AddRange(db.items);all.AddRange(db.essences);
            var owned=new SortedSet<string>(StringComparer.Ordinal);
            var need=new SortedSet<string>(StringComparer.Ordinal);
            var blocked=new SortedSet<string>(StringComparer.Ordinal);
            foreach(var row in all){
                if(row==null||!row.needUnlock)continue;
                string key=row.type+"|"+row.name;
                if(row.unlocked)owned.Add(key);
                else if(!row.obtainable || (int)row.dlcTitle>=0&&!row.dlcPurchased)blocked.Add(key);
                else need.Add(key);
            }
            need.ExceptWith(owned);blocked.ExceptWith(owned);blocked.ExceptWith(need);
            s.unlocked=owned.ToArray();s.missing=need.ToArray();s.unavailable=blocked.ToArray();
            return s;
        }
    }
}
