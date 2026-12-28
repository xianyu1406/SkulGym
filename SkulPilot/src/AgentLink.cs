using System;
using System.Collections;
using System.Reflection;
using System.Threading;
using BepInEx;
using HarmonyLib;
using UnityEngine;
using InControl;
using UserInput;
using Characters;
using Characters.Controllers;
using Data;
using Level;
using Platforms;
using Platforms.Steam;
using Singletons;
using Services;

namespace SkulGym {
    [BepInPlugin("local.skulgym.bridge","SkulGym","1.0.0")]
    public sealed class Bridge : BaseUnityPlugin {
        static Bridge instance; internal static UnityEngine.SceneManagement.Scene HostScene { get { return instance.gameObject.scene; } }
        static Channel channel;
        static string secret;
        static bool boot, isolated, controlled, loading, quitting, sleeping;
        static bool startNextFrame,draining;
        static int pendingLoads;
        static int lastFrame = -1, mask, remaining, episodeFrame, room, lastMapFrame, loads;
        static int closeIn;
        static bool later;
        static void ClearAtExit(){
            ExitSequence.Same(Level.currentChapter);
            EventReceipt.Mark("cleanup-start",episodeFrame,room,pendingLoads);
            LeaveMenus();Level.currentChapter.Clear();
            EventReceipt.Mark("cleanup-end",episodeFrame,room,pendingLoads);
        }
        static Job active;
        static Command command;
        static string outcome="";
        static int[] caps;
        static string[] names;
        static DateTime started;
        static LevelManager Level {get{return Singleton<Service>.Instance.levelManager;}}
        static Harmony patches;
        static void Hook(Type type,string method,string handler,bool after=false) {
            MethodInfo src=AccessTools.Method(type,method);
            if(src==null)throw new MissingMethodException(type.Name,method);
            var callback=new HarmonyMethod(typeof(Bridge),handler);
            patches.Patch(src,after?null:callback,after?callback:null);
        }
        void Awake() {
            secret=Environment.GetEnvironmentVariable("SKULGYM_TOKEN");
            int port;
            if(String.IsNullOrEmpty(secret) || secret.Length<32 ||
                !int.TryParse(Environment.GetEnvironmentVariable("SKULGYM_PORT"),out port)) return;
            instance=this;
            try {
                patches=new Harmony("local.skulgym.bridge");
                Hook(typeof(SteamSaveSystem),"Save","AllowPrivateExport");
                Hook(typeof(SteamPlatform),"SaveDataToFile","ProtectPlatform");
                Hook(typeof(SteamPlatform),"SetAchievement","Block");
                Hook(typeof(SteamSaveSystem),"Load","NewProfile");
                Hook(typeof(GameData.Progress),"SetRescued","OnRescue",true);
                Hook(typeof(GameData.Gear),"SetUnlocked","GearUnlocked",true);
                Hook(typeof(Scenes.Main),"CWaitForInput","SkipKey");
                Hook(typeof(LevelManager),"LoadGame","TitleReady");
                TerminalInput.Install(patches);
                Hook(typeof(LevelManager),"InvokeOnMapChangedAndFadeIn","Entered",true);
                Hook(typeof(InputManager),"UpdateInternal","GateFrame");
                Hook(typeof(PlayerAction),"UpdateBindings","Bind");
                Hook(typeof(Runnables.Customs.DropFragments),"CLoad","TrackLoad",true);
                Hook(typeof(Chapter),"CChangeMap","TrackLoad",true);
                Hook(typeof(Chronometer.Global),"get_deltaTime","GameDelta");ContactLog.Install(patches);LiveObjects.Install(patches);ActiveAttacks.Install(patches);
                
                patches.Patch(AccessTools.Method(typeof(Chapter),"Enter",Type.EmptyTypes),
                    new HarmonyMethod(typeof(Setup),"BeforeEntry"));
                Hook(typeof(GameData.Save),"ResetRandomSeed","SeedLeaving",true);
                patches.Patch(AccessTools.Method(typeof(Hardmode.Darktech.DarktechManager),"TryUnlock"),null,new HarmonyMethod(typeof(Profile),"ApplyAfterCastleUnlock"));
                Hook(typeof(UI.GameResult),"ShowEndingResult","Won");
                Hook(typeof(UI.EndingGameResult),"Show","Won");
                // After the game's onDie revival checks, suppress queued result/return-to-castle work.
                Hook(typeof(Characters.Player.HandlePlayerDeath),"OnPlayerDied","Died");
                if(!NativeSlot.Enabled)Hook(typeof(Characters.Player.PlayerCameraController),"OnDie","Block");
                Application.runInBackground=true;
                AudioListener.volume=0;
                channel=new Channel(port);
                Logger.LogInfo("Training bridge started on loopback.");
            }catch(Exception e){
                Logger.LogError(e);
                Application.Quit();
            }
        }
        static void OnRescue(Level.Npc.NpcType __0,bool __1){
            if(boot && isolated && controlled)Rescues.Completed(__0,__1);
        }
        static void GearUnlocked(string __0,string __1,bool __2){if(boot && controlled && isolated && __2)Profile.Unlock(__0,__1);}
        static bool Block(){return false;}
        // Both coroutines run on the persistent CoroutineProxy. Let them finish
        // before destroying the scene that owns their destination objects.
        static void TrackLoad(ref IEnumerator __result) {__result=Tracked(__result);}
        static IEnumerator Tracked(IEnumerator task){
            pendingLoads++;EventReceipt.Mark("load-start",episodeFrame,room,pendingLoads);
            try {
                while(task.MoveNext())yield return task.Current;
            } finally {
                pendingLoads--;EventReceipt.Mark("load-end",episodeFrame,room,pendingLoads);
                var disposable=task as IDisposable;
                if(disposable!=null)disposable.Dispose();
            }
        }
        static void SeedLeaving(){if(boot && !NativeSlot.Enabled)Setup.SeedCastle();}
        static bool GameDelta(ChronometerBase __instance,ref float __result){
            if(!boot || Time.captureFramerate!=60)return true;
            __result=__instance.timeScale/60f;
            return false;
        }
        static bool AllowPrivateExport(SteamSaveSystem __instance){return NativeSlot.Approve(__instance);}
        static bool ProtectPlatform(SteamPlatform __instance){NativeSlot.Synchronize(__instance);return false;}
        static bool NewProfile(SteamSaveSystem __instance,ref SaveFileModel __result) {
            __result=NativeSlot.Enabled?NativeSlot.Open(__instance):new SaveFileModel();
            isolated=true;
            return false;
        }
        static IEnumerator TitleFade() {
            GameResourceLoader.instance.WaitForStrings();
            yield return null;
            yield return Singleton<Service>.Instance.fadeInOut.CFadeOut();
        }
        static bool SkipKey(ref IEnumerator __result){
            __result=TitleFade();
            return false;
        }
        static bool resuming,terminalUI;
        static int terminalSteps,terminalStart,terminalSubmits;
        static bool IsHome(){
            if(Level==null||Level.currentChapter==null)return false;
            var kind=Level.currentChapter.type;
            return kind==Chapter.Type.Castle || kind==Chapter.Type.HardmodeCastle;
        }
        static void Settle(){
            // The original ending and death screens own persistent progression.
            // Only emit ordinary Submit input until the game loads the castle.
            terminalSteps++;
            mask=0;
            if(IsHome() && Level.player!=null && Time.frameCount>lastMapFrame+20 &&
               room>terminalStart && !GameData.Save.instance.hasSave){
                terminalUI=false;Reply();return;
            }
            if(terminalSteps>=command.frames){Reply();return;}
            TerminalInput.stats.controls++;
            if(!IsHome()&&terminalSteps%12==2){
                var credits=UnityEngine.Object.FindObjectOfType<EndingCredit.CreditRoll>();
                mask=(credits!=null&&credits.isActiveAndEnabled&&credits.active)?1<<13:1<<12;
                terminalSubmits++;
            }
        }
        static bool TitleReady(){
            if(!isolated) {instance.Logger.LogError("No private save model");Application.Quit();return false;}
            if(NativeSlot.Enabled && (resuming||terminalUI))return true;
            if(!NativeSlot.Enabled)Profile.LoadGears();
            boot=true;
            QualitySettings.vSyncCount=0;
            Application.targetFrameRate=60;
            AudioListener.volume=0;
            caps=Setup.Limits();
            instance.Logger.LogInfo("Ready. Game "+Application.version+" traits "+string.Join(",",Array.ConvertAll(caps,x=>x.ToString())));
            return false;
        }
        static void Entered(){
            if(startNextFrame || draining)return;
            room++;
            if(NativeSlot.Enabled && !terminalUI)
                requestedLevel=GameData.HardmodeProgress.hardmode?GameData.HardmodeProgress.hardmodeLevel:-1;
            lastMapFrame=Time.frameCount;EventReceipt.Mark("entered",episodeFrame,room,pendingLoads);
            loads++;
            loading=false;
        }
        internal static string WinOrigin="";
        static int victoryFrame,initialWins,requestedLevel;
        static bool ReadCredit(){
            return requestedLevel<0 || GameData.HardmodeProgress.clearedLevel>=requestedLevel && GameData.HardmodeProgress.clearedCount>initialWins;
        }
        static void Won(System.Reflection.MethodBase __originalMethod){
            if(WinOrigin==""){
                WinOrigin=__originalMethod.DeclaringType.FullName+"."+__originalMethod.Name;
                victoryFrame=episodeFrame;
            }
            if(ReadCredit())outcome="victory";
        }
        static bool Died(){outcome="death";return NativeSlot.Enabled;}
        internal static int Index(PlayerAction a) {
            var m=KeyMapper.Map;
            if(m==null)return -1;
            if(a==m.Left)return 0;
            if(a==m.Right)return 1;
            if(a==m.Up)return 2;
            if(a==m.Down)return 3;
            if(a==m.Jump)return 4;
            if(a==m.Dash)return 5;
            if(a==m.Attack)return 6;
            if(a==m.Skill1)return 7;
            if(a==m.Skill2)return 8;
            if(a==m.Swap)return 9;
            if(a==m.Quintessence)return 10;
            if(a==m.Interaction)return 11;
            if(a==m.Submit)return 12;
            if(a==m.Cancel)return 13;
            if(a==m.Inventory)return 14;
            if(a==m.UiInteraction1)return 15;
            if(a==m.UiInteraction2)return 16;
            if(a==m.UiInteraction3)return 17;
            return -1;
        }
        internal static int held, pressed, released, sampled, bindFrame;
        internal static int ActiveUIInput {
            get{return isolated&&NativeSlot.Enabled&&controlled&&terminalUI&&active!=null&&command!=null&&
                command.op=="settle"?mask:-1;}
        }
        static bool Bind(PlayerAction __instance,ulong updateTick,float deltaTime) {
            if(!boot)return true;
            int i=Index(__instance);
            __instance.CommitWithValue(i>=0 && (mask & 1<<i)!=0 ? 1f:0f,updateTick,deltaTime);
            if(i>=0) {
                if(bindFrame!=Time.frameCount) {
                    held=pressed=released=sampled=0;
                    bindFrame=Time.frameCount;
                }
                sampled|=1<<i;
                if(__instance.IsPressed) held|=1<<i;
                if(__instance.WasPressed) pressed|=1<<i;
                if(__instance.WasReleased) released|=1<<i;
            }
            return false;
        }
        static void Wake(){
            if(sleeping){Chronometer.global.DetachTimeScale(instance);sleeping=false;}
        }
        static void Pause(){
            if(!sleeping){Chronometer.global.AttachTimeScale(instance,0f);sleeping=true;}
        }
        static void LeaveMenus(){
            // Inventory/shop and pause panels own the input lock while enabled.
            // Close them before the character they reference leaves the scene.
            for(int n=0;n<24 && UI.Dialogue.anyDialogueOpened;n++){
                var panel=UI.Dialogue.GetCurrent();
                if(panel==null)break;
                panel.Close();
            }
        }
        static void Reply(string err=null,bool state=false) {
            var r=new Response {id=command==null ? -1 : command.id, ok=err==null, error=err, version=Application.version,
                ready=boot, isolated=isolated};
            if(command!=null && command.op=="status"){r.caps=caps;r.names=names;}
            string raw=JsonUtility.ToJson(r);
            if(err==null&&command!=null&&command.op=="settle")
                raw=raw.Substring(0,raw.Length-1)+",\"home\":"+(!terminalUI?"true":"false")+",\"presses\":"+terminalSubmits+",\"terminal\":"+JsonUtility.ToJson(TerminalInput.stats)+",\"scene\":\""+(Level.currentChapter==null?"":Level.currentChapter.type.ToString())+"\"}";
            if(err==null && command!=null && (command.op=="inspect"||command.op=="export"))
                raw=raw.Substring(0,raw.Length-1)+",\"campaign\":"+JsonUtility.ToJson(NativeSlot.Observe())+"}";
            if(state){
                // A batch reply and the next automatic decision can observe
                // the very same tick. Only the latter consumes callback events.
                bool consume=command==null||command.op!="auto"||outcome!=""||Pilot.End;
                var snapshot=Sensors.Read(Level,episodeFrame,room,outcome,consume);
                snapshot.why=Pilot.Why;Pilot.Report(snapshot);Field.AttachTerrain(snapshot);
                raw=raw.Substring(0,raw.Length-1)+",\"state\":"+JsonUtility.ToJson(snapshot)+"}";
            }
            active.result=raw;
            active.done.Set();
            active=null;command=null;
        }
        static void Process() {
            command=JsonUtility.FromJson<Command>(active.raw);
            if(command==null || command.token!=secret){Reply("unauthorized");return;}
            if(command.op=="status"){Reply();return;}
            EventReceipt.Command(command.op);
            if(command.op=="quit"||command.op=="export"||command.op=="settle")
                EventReceipt.Mark(command.op,episodeFrame,room,pendingLoads);
            if(command.op=="quit"){
                QueryAudit.Close();Pilot.Close();Reply();quitting=true;Wake();closeIn=3;
                if(loads>0 && Level.currentChapter!=null){
                    later=ExitSequence.Begin(pendingLoads,episodeFrame,room,Level.currentChapter);
                    if(!later)ClearAtExit();
                }
                return;
            }
            if(!boot || !isolated){Reply("Game not ready");return;}
            if(command.op=="inspect" || command.op=="export"){
                if(!NativeSlot.Enabled){Reply("Not a private native session");return;}
                if(command.op=="export"){
                    if(outcome!="" && (terminalUI || GameData.Save.instance.hasSave || !IsHome())){Reply("Result screen is not settled");return;}
                    NativeSlot.Export();
                }
                Reply();return;
            }
            if(command.op=="resume"){
                if(!NativeSlot.Enabled||controlled||loads!=0||loading){Reply("Cannot resume");return;}
                EventReceipt.Start();EventReceipt.Mark("begin",0,0,pendingLoads);
                var view=NativeSlot.Observe();
                TerminalInput.Begin(view);
                Profile.configuring=null;Profile.NativeGears(view);
                ActiveAttacks.Reset();Pilot.Reset();WinOrigin="";Rescues.Start();
                requestedLevel=view.mirrorMode?view.selectedMirror:-1;initialWins=view.mirrorWins;victoryFrame=-1;
                Wake();controlled=false;mask=remaining=episodeFrame=room=0;outcome="";
                started=DateTime.UtcNow;loading=true;Time.captureFramerate=60;Application.targetFrameRate=-1;
                try{resuming=true;Level.LoadGame();}finally{resuming=false;}
                return;
            }
            if(command.op=="reset") {
                if(NativeSlot.Enabled){Reply("Reset forbidden on native saves");return;}
                Setup.Validate(command,caps);Profile.configuring=command;
                ActiveAttacks.Reset();Pilot.Reset();WinOrigin="";
                requestedLevel=command.difficulty;initialWins=command.wins;victoryFrame=-1;
                Wake();
                controlled=false;
                mask=remaining=episodeFrame=room=0;
                outcome="";
                started=DateTime.UtcNow;
                loading=true;
                if(loads>0 && Level.currentChapter!=null) {
                    LeaveMenus();
                    draining=true;
                }else Setup.Start(Level,command,false);
                return;
            }
            if(!controlled){Reply("Call reset first");return;}
            if(command.op=="settle"){
                if(!NativeSlot.Enabled||outcome==""||command.frames<1||command.frames>1200){Reply("No native result screen");return;}
                if(!terminalUI){terminalStart=room;terminalUI=true;terminalSubmits=0;}
                terminalSteps=0;Wake();mask=0;return;
            }
            if(command.op=="observe"){Reply(null,true);return;}
            if(command.op!="step" && command.op!="auto"){Reply("Unknown operation");return;}
            if(outcome!=""){Reply("Episode finished, call reset");return;}
            if(command.frames<1 || command.frames>1200 || command.mask<0 || command.mask>=1<<18 ||
               (command.mask & 3)==3 || (command.mask & 12)==12){Reply("Invalid frames or buttons");return;}
            Wake();
            remaining=command.frames;
            mask=command.mask;
            if(command.op=="auto") Decide();
        }
        static void Decide(){
            EventReceipt.Command("decide");
            QueryAudit.Begin(episodeFrame,room);
            var s=Sensors.Read(Level,episodeFrame,room,outcome);
            mask=Pilot.Plan(s);
            if(mask<0 || mask>=1<<18 || (mask&3)==3 || (mask&12)==12)
                throw new InvalidOperationException("Invalid button chord");
            EventReceipt.Issued(s,mask);EventReceipt.Observe(s,pendingLoads);
            Pilot.Record(s,mask);
        }
        static void Tick(){
            if(active!=null&&command.op=="settle"){
                Settle();
                if(active!=null)return;
            }
            if(active!=null && (command.op=="reset" || command.op=="resume")) {
                if(draining){
                    if(pendingLoads!=0) {
                        if((DateTime.UtcNow-started).TotalSeconds>15){
                            draining=false;loading=false;Reply("Map still loading; old scene preserved");
                        }
                        return;
                    }
                    // Let the outgoing map detach listeners while the old player still exists.
                    draining=false;
                    startNextFrame=true;
                    Level.currentChapter.Clear();
                    return;
                }
                if(startNextFrame) {
                    startNextFrame=false;
                    Setup.Start(Level,command,true);
                    return;
                }
                if((DateTime.UtcNow-started).TotalSeconds>60){
                    loading=false; Reply("Timed out waiting for room entry");return;
                }
                if(loading || Level.player==null || Time.frameCount<=lastMapFrame+2)return;
                int elapsed=Time.frameCount-lastMapFrame;
                if(command.start==4){
                    if(elapsed>12000){mask=0;Reply("Dark Skul encounter did not become playable");return;}
                    if(!GameData.HardmodeProgress.instance.demonCastleDefense.encounteredHiddenBoss){
                        mask=PlayerInput.blocked.value ? (elapsed%8==0 ? 1<<12 : 0) : 1 | (Level.player.transform.position.x < -8 && elapsed%16<8 ? 1<<11:0);
                        return;
                    }
                }
                if((command.skipStory || command.start==4) && PlayerInput.blocked.value && elapsed<12000) {
                    mask=elapsed%12==0 ? 1<<12:0;
                    return;
                }
                mask=0;
                if(command.skipStory && PlayerInput.blocked.value){Reply("Opening sequence still owns input");return;}
                Application.targetFrameRate=command.fps==0?-1:command.fps;
                names=Setup.Names();
                if(command.op=="reset")Setup.Check(command,Level);
                else requestedLevel=GameData.HardmodeProgress.hardmode?GameData.HardmodeProgress.hardmodeLevel:-1;
                Profile.configuring=null;Rescues.Start();
                controlled=true;
                Reply(null,true);
            } else if(active!=null && (command.op=="step" || command.op=="auto")){
                episodeFrame++;EventReceipt.Completed(episodeFrame);
                if(victoryFrame>=0 && outcome=="" && (ReadCredit() || TerminalInput.ExistingCredit(Level,requestedLevel,episodeFrame,Pilot.KingFrame) || episodeFrame-victoryFrame>=7200))outcome="victory";
                if(Level.player!=null && Level.player.health!=null && Level.player.health.dead && outcome=="")outcome="death";
                if(--remaining>0 && outcome=="" && !Pilot.End){
                    if(command.op=="auto")Decide();
                    return;
                }
                Pilot.Flush();
                mask=0;
                Reply(null,true);
            }
            while(active==null && !quitting){
                // For a connected fast client the simulation stops here between steps.
                // For an idle client keep pumping Unity's window and pause its game clock.
                active=CommandWait.Next(channel,controlled && !sleeping);
                if(active==null) {
                    if(controlled)Pause();
                    return;
                }
                Process();
            }
        }
        static void GateFrame() {
            if(!boot || quitting || channel==null || Time.frameCount==lastFrame)return;
            lastFrame=Time.frameCount;
            SafeTick();
        }
        static void SafeTick(){
            try{Tick();}
            catch(Exception e){
                instance.Logger.LogError(e);
                var diagnostic=Environment.GetEnvironmentVariable("PILOT_LOG");
                if(!string.IsNullOrEmpty(diagnostic)){
                    try{System.IO.File.AppendAllText(System.IO.Path.Combine(diagnostic,"exception.log"),e.ToString()+Environment.NewLine);}catch(System.IO.IOException){}
                }
                mask=0;
                if(active!=null)Reply(e.GetType().Name+": "+e.Message);
                else {Wake();controlled=false;}
            }
        }
        void Update(){
            if(instance!=this || channel==null)return;
            if(quitting){
                ExitSequence.Mark("update",episodeFrame,room,pendingLoads);
                if(--closeIn==0){
                    if(later){later=false;ClearAtExit();}
                    ExitSequence.Mark("application-quit",episodeFrame,room,pendingLoads);
                    Application.Quit();
                }
                return;
            }
            if(!boot)SafeTick();
            // Some loading screens temporarily stop InControl.
            else if(Time.frameCount>lastFrame+3 && (!controlled || loading || terminalUI)) GateFrame();
        }
        void OnApplicationQuit(){ExitSequence.Mark("shutdown",episodeFrame,room,pendingLoads);EventReceipt.Finish();ExitSequence.Finish();if(channel!=null)channel.Close();QueryAudit.Close();Pilot.Close();}
    }
}

