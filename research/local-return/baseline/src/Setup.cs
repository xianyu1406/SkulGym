using System;
using System.Linq;
using Characters;
using Data;
using Level;
using HarmonyLib;
using UnityEngine;
using Singletons;
using Hardmode.Darktech;

namespace SkulGym {
    internal static class Setup {
        public static int[] Limits() {
            var w=WitchSettings.instance;
            return new [] { w.골수이식_비용.Length,w.신속한탈골_비용.Length,w.영양공급_비용.Length,w.외골격강화_비용.Length,
                w.통뼈_비용.Length,w.골절상면역_비용.Length,w.육중한뼈대_비용.Length,w.재조립_비용.Length,
                w.영혼가속_비용.Length,w.선조의의지_비용.Length,w.날카로운정신_비용.Length,w.고대연금술_비용.Length };
        }
        internal static WitchBonus.Bonus[] Applied() {
            var w=WitchBonus.instance;
            return w.skull.list.Concat(w.body.list).Concat(w.soul.list).ToArray();
        }
        public static string[] Names(){return Applied().Select(b=>b.displayName).ToArray();}
        public static int[] Levels(){return Applied().Select(b=>b.level).ToArray();}
        public static void Validate(Command c,int[] caps) {
            if(c.difficulty < -1 || c.difficulty > GameData.HardmodeProgress.maxLevel || (c.difficulty>=0 && c.rookie))
                throw new ArgumentException("Expected normal (-1) or Dark Mirror 0-10. Rookie only works in normal.");
            if(c.traits==null || c.traits.Length!=12)throw new ArgumentException("Expected 12 trait levels");
            for(int i=0;i<12;i++) if(c.traits[i]<0 || c.traits[i]>caps[i])
                throw new ArgumentException("Trait "+i+" outside its level range");
            if(c.chapter<0 || c.chapter>(c.difficulty<0?5:6))
                throw new ArgumentException("Unknown starting chapter");
            if(c.start<0 || c.start>5 || (c.start==1 && c.chapter!=1) || (c.start==2 && c.chapter==0) ||
                (c.start>=3 && c.chapter!=6) || c.clues<0 || c.clues>63 || (c.difficulty<0 && c.clues!=0))
                throw new ArgumentException("Unsupported start");
            if(c.history && (c.difficulty<0 || c.clearedThrough<Math.Max(-1,c.difficulty-1) ||
                c.clearedThrough>10 || c.wins<c.clearedThrough+1))throw new ArgumentException("Bad Dark Mirror history");
            if(c.start==4 && c.clues!=63)throw new ArgumentException("Dark Skul needs all six clues");
            if(c.fps<0 || c.fps>500)throw new ArgumentException("Bad FPS limit");
        }
        static Chapter.Type Target(Command c) {
            bool mirror=c.difficulty>=0;
            if(c.chapter==0)return mirror?Chapter.Type.HardmodeCastle:Chapter.Type.Castle;
            return (Chapter.Type)((int)(mirror?Chapter.Type.HardmodeChapter1:Chapter.Type.Chapter1)+c.chapter-1);
        }
        static void Seed(int seed) {
            UnityEngine.Random.InitState(seed);
            ((IntData)AccessTools.Field(typeof(GameData.Save),"_randomSeed").GetValue(GameData.Save.instance)).value=seed;
        }
        static int pendingSeed;
        static Command entering;
        internal static bool BeforeEntry(Chapter __instance) {
            if(entering==null)return true;
            Command c=entering;
            entering=null;
            Seed(c.seed);
            var defense=GameData.HardmodeProgress.instance.demonCastleDefense;
            for(int i=0;i<6;i++)
                defense.SetHiddenBossClues((Hardmode.DCDefense.HiddenBossClues.Type)i,(c.clues & 1<<i)!=0);
            if(c.start==4 && c.clues==63)defense.openedHiddenBossDoor=true;
            if(GameData.HardmodeProgress.clearedLevel>=0) {
                var manager=Singleton<DarktechManager>.Instance;
                if(manager!=null){
                    var levels=manager.darkTechByLevels;
                    for(int i=0;i<Math.Min(GameData.HardmodeProgress.clearedLevel+1,levels.Length);i++){
                        if(levels[i].types==null)continue;
                        foreach(var t in levels[i].types) {
                            GameData.HardmodeProgress.unlocked.SetData(t,true);
                            GameData.HardmodeProgress.activated.SetData(t,Profile.Permitted(t,c.techMask));
                        }
                    }
                }
            }
            Profile.ApplyTech(c);
            if(c.start==0)return true;
            if(c.start>=3)__instance.Enter(0,c.start==5?2:1,0);
            else if(c.start==2 && c.chapter==6)__instance.Enter(0,2,0);
            else if(c.start==1)__instance.Enter(0,1,0);
            else __instance.Enter(__instance.stages.Length-1,0,0);
            return false;
        }
        public static void SeedCastle(){
            var ch=Singleton<Services.Service>.Instance.levelManager.currentChapter;
            if(ch!=null && (ch.type==Chapter.Type.Castle || ch.type==Chapter.Type.HardmodeCastle))Seed(pendingSeed);
        }
        public static void Start(LevelManager level,Command c,bool again) {
            if(again)level.Unload();
            Application.targetFrameRate=-1;
            Time.captureFramerate=60;
            GameData.Save.instance.ResetAll();
            GameData.Progress.ResetAll();
            GameData.HardmodeProgress.ResetAll();
            GameData.Currency.ResetAll();
            Profile.LoadWallet();
            GameData.Buff.ResetAll();
            GameData.Generic.tutorial.End();
            GameData.Generic.normalEnding=c.difficulty>=0;
            GameData.HardmodeProgress.hardmode=c.difficulty>=0;
            GameData.HardmodeProgress.hardmodeLevel=Math.Max(0,c.difficulty);
            GameData.HardmodeProgress.clearedLevel=c.history?c.clearedThrough:Math.Max(-1,c.difficulty-1);
            GameData.HardmodeProgress.clearedCount=c.history?c.wins:Math.Max(0,c.difficulty);
            GameData.Settings.easyMode=c.rookie;
            if(c.skipStory){
                foreach(var f in GameData.Progress.cutscene) f.Value.value=true;
                foreach(var f in GameData.Progress.skulstory) f.Value.value=true;
                GameData.Progress.arachneTutorial=true;
            }
            var w=GameData.Progress.witch;
            for(int i=0;i<4;i++){
                w.skull[i].value=c.traits[i];
                w.body[i].value=c.traits[i+4];
                w.soul[i].value=c.traits[i+8];
            }
            w.Save();
            pendingSeed=c.seed;
            entering=c;
            Seed(c.seed);
            level.Load(Target(c));
        }
        public static void Check(Command c,LevelManager level) {
            if(level.currentChapter.type!=Target(c) || GameData.HardmodeProgress.hardmode!=(c.difficulty>=0)
                || (c.difficulty>=0 && GameData.HardmodeProgress.hardmodeLevel!=c.difficulty)
                || GameData.Settings.easyMode!=c.rookie || !c.traits.SequenceEqual(Levels()))
                throw new InvalidOperationException("Game did not apply the requested start, mode or traits");
            if(GameData.Save.instance.randomSeed!=c.seed)
                throw new InvalidOperationException("Game seed differs: "+GameData.Save.instance.randomSeed);
        }
    }
}
