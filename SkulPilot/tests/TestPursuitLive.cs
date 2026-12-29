// Assemble this standalone fixture without the game. The same decision and
// observer write paths are compiled as in the isolated client.
using System;
using System.IO;
using System.Collections.Generic;
using System.Text;
using SkulGym;

namespace SkulGym {
    internal sealed class State {
        public int frame,room=1,held,sampled=262143,enemyCount=1;
        public float footX,footY,dt=1f/60,unityDt=1f/60;
        public string actionType="",skull="test",map="sample";
        public bool grounded=true,transformed,evasion;
        public int[] enemyIds={7};
        public float[] enemies={0,0,0,0,100,100,0,0,0,0,0,0,0};
        public float[] enemyBoxes={1.1f,3,1.9f,4.4f};
        public JumpWitness.Sample jumpEvidence;
        public CharacterRates.Snapshot characterRates;
    }
    internal static class ThreatTrace {internal static bool Active=true;}
    internal static class CharacterRates {
        internal struct ClockState {internal float elapsed;}
        internal struct Snapshot {internal int mask;internal ClockState animation;}
    }
    internal static class JumpWitness {
        internal const int AirObserved=256,Read=1,Blocked=8;
        internal static bool Active=true;
        internal struct Sample {
            internal int total,used,flags,epoch,active,groundJumps,airJumps,drops,other;
        }
    }
    internal sealed class EscapePlan {
        internal void Reset(){}
        internal bool Exposures(State s,JointHorizon collector){return true;}
    }
    internal sealed partial class Walk {
        internal int room=1,version=3;
        internal string map="sample";
        internal float[] geometry={},spikes={};
        internal readonly MotionFeedback motor=new MotionFeedback();
        internal sealed class Floor {
            internal float l=-11,r=11,y=0;
            internal int id=0;
            internal bool thin,pad,harm;
        }
        internal List<Floor> floors=new List<Floor>{new Floor()};
        internal Floor Here(float x,float y){return floors[0];}
        internal static class JointStudy {internal static bool Active=true;}
        internal static class ActionStudy {internal static int Actor(int t){return 7;}}
        internal static MotorFrame Motor(State s,int floor){
            return new MotorFrame{tick=s.frame,ground=true,valid=true,surface=floor,width=.23f,height=1f,heading=1,
                room=1,form="test",held=s.held};
        }
    }
}

internal class TestPursuitLive {
    static int tests;
    static void Need(bool b){if(!b)throw new InvalidDataException("local pursuit fixture "+tests);tests++;}
    static byte[] Table(){
        var p=new MemoryStream();var w=new BinaryWriter(p);
        w.Write(Encoding.ASCII.GetBytes("SGRATES1"));w.Write(1);w.Write((byte)0);
        w.Write(0);w.Write(24);w.Write(24);w.Write(24);w.Write(24);w.Flush();
        return p.ToArray();
    }
    static void Run(string dir,string condition,bool treatment,int stop){
        var path=Path.Combine(dir,condition+stop.ToString()+(treatment?"on":"off"));
        Directory.CreateDirectory(path);
        byte[] allocation=new byte[32];allocation[0]=treatment?(byte)1:(byte)0;
        Environment.SetEnvironmentVariable("GYM_PURSUIT",condition);
        Environment.SetEnvironmentVariable("GYM_PURSUIT_ARMS",condition=="observe"?null:Convert.ToBase64String(allocation));
        var hero=new State();
        hero.jumpEvidence=new JumpWitness.Sample{total=1,epoch=1,active=1,flags=257};
        hero.characterRates=new CharacterRates.Snapshot{mask=4,animation=new CharacterRates.ClockState{elapsed=1f/60}};
        var walk=new Walk();
        StageSignals.StartObservation(path);
        Walk.LocalPursuit.Start(path,"control");
        int previous=0;int changed=0;
        for(int t=0;t<125;t++){
            hero.frame=t;hero.held=previous;
            StageSignals.Begin(t);
            int key=t==0||t==4||t==120?18:2;
            if(t==2){
                if(stop==1)hero.actionType="other";
                if(stop==2)hero.characterRates.animation.elapsed=.005f;
                if(stop==3)hero.enemyIds[0]=77;
                if(stop==4)hero.jumpEvidence.groundJumps=1;
            }
            StageSignals.At(0,t==2&&stop==5?64:key);StageSignals.At(7,key);StageSignals.At(9,key);
            int response=Walk.LocalPursuit.Decide(walk,hero,key,t==2&&stop==6);
            StageSignals.At(10,response);
            StageSignals.Finish(t,hero.room,response);
            if(t==2)Need((response!=key)==(condition=="random"&&treatment&&stop==0));
            if(response!=key){
                Need(response==18&&key==2&&condition=="random"&&treatment);
                changed++;
            }
            previous=response;
        }
        Walk.LocalPursuit.Close();StageSignals.Close();
        Need(changed<=1 && !Walk.LocalPursuit.Active);
        if(stop==0)Need(changed==(treatment?1:0));
        Console.WriteLine("PASS "+Path.GetFileName(path)+" changes "+changed);
    }
    public static void Main(string[] args){
        Environment.SetEnvironmentVariable("PILOT_EVIDENCE_ONLY","yes");
        Environment.SetEnvironmentVariable("GYM_PURSUIT_COUNTS",Convert.ToBase64String(Table()));
        Run(args[0],"observe",false,0);
        Run(args[0],"random",false,0);
        for(int i=0;i<=6;i++)Run(args[0],"random",true,i);
        Console.WriteLine("PASS "+tests+" stage, command, time, binding and intervention checks");
    }
}
