// Standalone writer fixture. Compile with ThreatTrace.cs only.
// It has no dependency on installed game libraries or running processes.
using System;
using System.IO;
namespace UnityEngine {
    internal static class Application {internal static bool isBatchMode=true;}
    internal static class SystemInfo {internal static Rendering.GraphicsDeviceType graphicsDeviceType=Rendering.GraphicsDeviceType.Null;}
}
namespace UnityEngine.Rendering {internal enum GraphicsDeviceType {Null,Test}}
namespace SkulGym {
    public sealed partial class State {
        public float dashCd,swapCd,motionTime,skill1Cd,skill2Cd,essenceCd;
        public bool hasDash,hasMotion,skill1Ready,skill2Ready,hasEssence,basicReady,repeatedBasic;
        public string actionType;
        public int frame,room,unityFrame,sampled,held,facing,airJumpCount,playerId,enemyCount,projectileCount;
        public float x,y,footX,footY,vx,vy,halfWidth,bodyHeight,hp,maxHp,shield,taken,dt,unityDt,actorDt;
        public float harm3,harm9,harm21,exposed9,legacyRisk,risk,adaptedRisk,policyRisk;
        public bool hasCollider,grounded,dashReady,evasion,invulnerability,blocked,dialogue,transformed,nativeJump;
        public bool swapReady,wallLeft,wallRight,ceiling,hasInvulnerability;
        public float[] enemies,enemyBoxes,projectiles,orbSizes,fists;
        public int[] enemyIds,projectileIds;
        public string[] attackNames;
    }
    internal static class Walk {internal static class JointStudy {internal static bool Active=true;}}
    internal static class NativeSlot {internal static bool Enabled=true;}
    internal static class StageSignals {internal static void StartObservation(string path){}}
    internal sealed class JointHorizon {
        internal struct Exposure {
            internal float x,y,vx,vy,w,h,amount,ux,uy,rx,ry;
            internal int start,end;
        }
        internal int hazardCount;
        internal Exposure[] hazards=new Exposure[2];
        internal void Clear(){hazardCount=0;}
    }
    internal sealed class EscapePlan {
        internal void Reset(){}
        internal bool Exposures(State s,JointHorizon collector){
            if(s.frame==1){
                collector.hazards[0]=new JointHorizon.Exposure{x=1.5f,y=.5f,vx=.2f,vy=.1f,w=.4f,h=.6f,amount=8,start=1,end=9};
                collector.hazardCount=1;
            }
            return true;
        }
    }
    internal static class CheckThreatTrace {
        static int tests;
        static void Need(bool ok){tests++;if(!ok)throw new Exception("check "+tests);}
        static void Reject(Action a){
            try{a();}catch(InvalidOperationException){tests++;return;}
            throw new Exception("accepted invalid request");
        }
        static State Sample(int tick){
            return new State{frame=tick,room=1,unityFrame=tick+30,sampled=262143,held=tick==0?0:2,playerId=-22,
                x=.2f,y=.5f,footX=.2f,footY=0,vx=1.5f,vy=0,halfWidth=.25f,bodyHeight=1.1f,hp=100,maxHp=104,dt=1f/60,unityDt=1f/60,
                hasCollider=true,hasDash=true,dashReady=true,hasInvulnerability=true,enemyCount=1,enemies=new float[13],enemyIds=new[]{-88},
                enemyBoxes=new[]{1f,2f,3f,4f},projectiles=new float[0],projectileIds=new int[0],orbSizes=new float[0]};
        }
        static int Main(string[] args){
            if(args.Length!=1||!Directory.Exists(args[0]))throw new ArgumentException("new empty folder");
            string folder=args[0];
            Environment.SetEnvironmentVariable("GYM_THREAT_TRACE",null);
            ThreatTrace.Start(folder,"control");Need(!ThreatTrace.Active);
            Environment.SetEnvironmentVariable("GYM_THREAT_TRACE","observe");
            Environment.SetEnvironmentVariable("PILOT_EVIDENCE_ONLY",null);
            Reject(()=>ThreatTrace.Start(folder,"control"));
            Environment.SetEnvironmentVariable("PILOT_EVIDENCE_ONLY","yes");
            Reject(()=>ThreatTrace.Start(folder,"bounded"));
            UnityEngine.Application.isBatchMode=false;
            Reject(()=>ThreatTrace.Start(folder,"control"));UnityEngine.Application.isBatchMode=true;
            NativeSlot.Enabled=false;Reject(()=>ThreatTrace.Start(folder,"control"));
            NativeSlot.Enabled=true;ThreatTrace.Start(folder,"control");Need(ThreatTrace.Active);
            Reject(()=>ThreatTrace.Start(folder,"control"));
            var a=Sample(0);ThreatTrace.Begin(0);ThreatTrace.Skill(a);ThreatTrace.Frame(a,2,-80,-80);
            ThreatTrace.Received(-88,-902,0,true);
            var b=Sample(1);ThreatTrace.Begin(1);
            b.projectileCount=1;b.projectiles=new[]{1.3f,0,.2f,.1f,.4f,8f};b.orbSizes=new[]{.4f,.6f};b.projectileIds=new[]{-902};
            b.observedBoxes=new[]{-8};b.observedSource=-88;b.attackNames=new[]{"sweep"};b.fists=new[]{1f,0f,2f,2f,0f,-.12f,1f};
            b.harm3=.1f;b.harm9=.2f;b.harm21=.3f;b.exposed9=.4f;b.legacyRisk=.5f;b.policyRisk=.26f;
            ThreatTrace.Sequence(b,true);ThreatTrace.Base(b);ThreatTrace.Trade(b);
            ThreatTrace.Price(b,2,.7f,.8f);ThreatTrace.Moving(b,true,false,0,1);
            ThreatTrace.Frame(b,2,-80,1);ThreatTrace.Received(-88,-902,8,false);
            Reject(()=>ThreatTrace.Begin(3));
            var c=Sample(2);c.hp=92;c.taken=8;c.evasion=true;c.hasMotion=true;c.actionType="Dash";c.dashReady=false;c.dashCd=.8f;
            ThreatTrace.Begin(2);ThreatTrace.Frame(c,0,1,1);
            ThreatTrace.Close();Need(!ThreatTrace.Active);
            Need(File.Exists(Path.Combine(folder,"threat-inputs.bin")));
            Need(File.Exists(Path.Combine(folder,"availability.bin")));
            Need(File.ReadAllLines(Path.Combine(folder,"hurt-receipts.tsv")).Length==3);
            Console.WriteLine("PASS standalone observation fixture "+tests);
            return 0;
        }
    }
}
