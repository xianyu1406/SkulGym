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
        static Bridge instance;
        static Channel channel;
        static string secret;
        static bool boot, isolated, controlled, loading, quitting, sleeping;
        static bool startNextFrame,draining;
        static int pendingLoads;
        static int lastFrame = -1, mask, remaining, episodeFrame, room, lastMapFrame, loads;
        static int closeIn;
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
                Hook(typeof(SteamSaveSystem),"Save","Block");
                Hook(typeof(SteamPlatform),"SaveDataToFile","Block");
                Hook(typeof(SteamPlatform),"SetAchievement","Block");
                Hook(typeof(SteamSaveSystem),"Load","NewProfile");
                Hook(typeof(Scenes.Main),"CWaitForInput","SkipKey");
                Hook(typeof(LevelManager),"LoadGame","TitleReady");
                Hook(typeof(LevelManager),"InvokeOnMapChangedAndFadeIn","Entered",true);
                Hook(typeof(InputManager),"UpdateInternal","GateFrame");
                Hook(typeof(PlayerAction),"UpdateBindings","Bind");
                Hook(typeof(Runnables.Customs.DropFragments),"CLoad","TrackLoad",true);
                Hook(typeof(Chapter),"CChangeMap","TrackLoad",true);
                Hook(typeof(Chronometer.Global),"get_deltaTime","GameDelta");
                Telemetry.Install(patches);
                patches.Patch(AccessTools.Method(typeof(Chapter),"Enter",Type.EmptyTypes),
                    new HarmonyMethod(typeof(Setup),"BeforeEntry"));
                Hook(typeof(GameData.Save),"ResetRandomSeed","SeedLeaving",true);
                Hook(typeof(UI.GameResult),"ShowEndingResult","Won");
                Hook(typeof(UI.EndingGameResult),"Show","Won");
                // After the game's onDie revival checks, suppress queued result/return-to-castle work.
                Hook(typeof(Characters.Player.HandlePlayerDeath),"OnPlayerDied","Died");
                Hook(typeof(Characters.Player.PlayerCameraController),"OnDie","Block");
                Application.runInBackground=true;
                AudioListener.volume=0;
                channel=new Channel(port); StartCoroutine(CameraStream.Observe());
                Logger.LogInfo("Training bridge started on loopback.");
            }catch(Exception e){
                Logger.LogError(e);
                Application.Quit();
            }
        }
        static bool Block(){return false;}
        // Both coroutines run on the persistent CoroutineProxy. Let them finish
        // before destroying the scene that owns their destination objects.
        static void TrackLoad(ref IEnumerator __result) {__result=Tracked(__result);}
        static IEnumerator Tracked(IEnumerator task){
            pendingLoads++;
            try {
                while(task.MoveNext())yield return task.Current;
            } finally {
                pendingLoads--;
                var disposable=task as IDisposable;
                if(disposable!=null)disposable.Dispose();
            }
        }
        static void SeedLeaving(){if(boot)Setup.SeedCastle();}
        static bool GameDelta(ChronometerBase __instance,ref float __result){
            if(!boot || Time.captureFramerate!=60)return true;
            __result=__instance.timeScale/60f;
            return false;
        }
        static bool NewProfile(ref SaveFileModel __result) {
            __result=new SaveFileModel();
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
        static bool TitleReady(){
            if(!isolated) {instance.Logger.LogError("No private save model");Application.Quit();return false;}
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
            lastMapFrame=Time.frameCount;
            loads++;
            loading=false;
        }
        static void Won(){outcome="victory";}
        static bool Died(){outcome="death";return false;}
        static int Index(PlayerAction a) {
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
            if(state){
                var snapshot=Sensors.Read(Level,episodeFrame,room,outcome);
                if(isolated && command.op=="step" && command.contactTest && command.frames==1)
                    Contact.Measure(Level.player,snapshot);
                string st=JsonUtility.ToJson(snapshot);
                string ev=String.Join(",",Array.ConvertAll(snapshot.events,e=>JsonUtility.ToJson(e)));
                string orbs=String.Join(",",Array.ConvertAll(snapshot.orbs,e=>JsonUtility.ToJson(e)));
                raw=raw.Substring(0,raw.Length-1)+",\"state\":"+st.Substring(0,st.Length-1)+",\"events\":["+ev+"],\"orbs\":["+orbs+"]}}";
            }
            active.result=raw;
            active.done.Set();
            active=null;command=null;
        }
        static void Process() {
            command=JsonUtility.FromJson<Command>(active.raw);
            if(command==null || command.token!=secret){Reply("unauthorized");return;}
            if(command.op=="status"){Reply();return;}
            if(command.op=="quit"){
                CameraStream.Finish(); Reply();quitting=true;Wake();closeIn=3;
                if(loads>0 && Level.currentChapter!=null){LeaveMenus();Level.currentChapter.Clear();}
                return;
            }
            if(!boot || !isolated){Reply("Game not ready");return;}
            if(command.op=="reset") {
                Setup.Validate(command,caps);
                Telemetry.Reset();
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
            if(command.op=="observe"){Reply(null,true);return;}
            if(command.op!="step"){Reply("Unknown operation");return;}
            if(outcome!=""){Reply("Episode finished, call reset");return;}
            if(command.frames<1 || command.frames>120 || command.mask<0 || command.mask>=1<<18 ||
               (command.mask & 3)==3 || (command.mask & 12)==12){Reply("Invalid frames or buttons");return;}
            Wake();
            remaining=command.frames;
            mask=command.mask; CameraStream.Mark(episodeFrame+1);
        }
        static void Tick(){
            if(active!=null && command.op=="reset") {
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
                Setup.Check(command,Level);
                controlled=true; CameraStream.StartEpisode();
                Reply(null,true);
            } else if(active!=null && command.op=="step"){
                episodeFrame++;
                if(Level.player!=null && Level.player.health!=null && Level.player.health.dead && outcome=="")outcome="death";
                if(--remaining>0 && outcome=="")return;
                mask=0;
                Reply(null,true);
            }
            while(active==null && !quitting){
                // For a connected fast client the simulation stops here between steps.
                // For an idle client keep pumping Unity's window and pause its game clock.
                active=channel.Take(controlled && !sleeping? 200:0);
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
                mask=0;
                if(active!=null)Reply(e.GetType().Name+": "+e.Message);
                else {Wake();controlled=false;}
            }
        }
        void Update(){
            if(instance!=this || channel==null)return;
            if(quitting){if(--closeIn==0)Application.Quit();return;}
            if(!boot)SafeTick();
            // Some loading screens temporarily stop InControl.
            else if(Time.frameCount>lastFrame+3 && (!controlled || loading)) GateFrame();
        }
        void OnApplicationQuit(){CameraStream.Finish();if(channel!=null)channel.Close();}
    }
}

