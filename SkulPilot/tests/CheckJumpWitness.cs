// Engine-free test of the read boundary and subscription lifetime.
// Compile only with JumpAccess.cs and JumpWitness.cs, not game assemblies.
using System;
using System.IO;
using SkulGym;
namespace Characters.Controllers {public enum Button { None,Jump }}
namespace Characters.Movements {
    public class Count {public int total;}
    public class Gate {public bool value;}
    public class Surface {
        public bool ignorePlatform;
        public bool onPlatform {get{throw new NullReferenceException("stale platform");}}
        public bool onTerrain {get{throw new NullReferenceException("stale terrain");}}
    }
    public class Movement {
        public enum JumpType {GroundJump,AirJump,DownJump}
        public delegate void OnJump(JumpType t,float power);
        public event OnJump onJump;
        public event Action onGrounded,onFall;
        public int currentAirJumpCount;
        public Count airJumpCount=new Count();
        public Gate blocked=new Gate();
        public bool binded;
        public Surface controller=new Surface();
        public void Send(JumpType t,float f){if(onJump!=null)onJump(t,f);}
        public void Land(){if(onGrounded!=null)onGrounded();}
        public void Fall(){if(onFall!=null)onFall();}
        public bool Empty(){return onJump==null&&onGrounded==null&&onFall==null;}
    }
}
namespace Characters {
    public class Key { public Controllers.Button button;public bool isActiveAndEnabled; }
    public class Character {
        public Movements.Movement movement=new Movements.Movement();
        public Key[] actions=new Key[0];
    }
}
namespace SkulGym {
    public sealed partial class State {
        public bool grounded,transformed,blocked,dialogue,nativeJump,hasCollider=true;
        public int frame,room=2,unityFrame,playerId=1,held,sampled=262143,airJumpCount;
        public float hp=10;
    }
    internal static class ThreatTrace {internal static bool Active;}
}
public class CheckJumpWitness {
    static void Check(bool ok,string label){if(!ok)throw new InvalidDataException(label);}
    static State Read(Characters.Character c,int k,int held,bool solid){
        State s=new State{grounded=solid,frame=k,unityFrame=10+k,held=held,airJumpCount=c.movement.currentAirJumpCount};
        JumpWitness.Observe(s,c);
        return s;
    }
    static void Want(State s,bool expected,int left){
        int n=1;
        Check(JumpWitness.Propose(s,s.held,ref n)==expected&&n==left,"availability");
    }
    public static void Main(string[] args){
        string folder=args[0];
        var p=new Characters.Character();var m=p.movement;
        m.airJumpCount.total=2;
        var q=Read(p,0,0,true);Want(q,false,1);Check(m.Empty(),"inactive");
        bool refusal=false;
        try{JumpWitness.Open(folder);}catch(InvalidOperationException){refusal=true;}
        Check(refusal,"research-only");
        ThreatTrace.Active=true;JumpWitness.Open(folder);
        q=Read(p,0,0,true);Want(q,true,2);
        q.jumpEvidence.surface=4;q.jumpEvidence.features=1;q.jumpEvidence.left=-4;q.jumpEvidence.right=3;
        Check(q.jumpEvidence.active==0&&!q.nativeJump,"normal jump is not a transform action");
        JumpWitness.Record(q,16);
        m.Send(Characters.Movements.Movement.JumpType.GroundJump,9);
        q=Read(p,1,16,false);Want(q,false,2);
        Check(q.jumpEvidence.groundJumps==1&&q.jumpEvidence.impulse==9,"launch");
        JumpWitness.Record(q,0);
        q=Read(p,2,0,false);Want(q,true,2);JumpWitness.Record(q,16);
        m.Send(Characters.Movements.Movement.JumpType.AirJump,8);
        m.currentAirJumpCount=1;
        q=Read(p,3,16,false);Want(q,false,1);
        JumpWitness.Record(q,0);
        q=Read(p,4,0,false);Want(q,true,1);JumpWitness.Record(q,16);
        m.Send(Characters.Movements.Movement.JumpType.AirJump,7);
        m.currentAirJumpCount=2;m.Fall();
        q=Read(p,5,16,false);Want(q,false,0);JumpWitness.Record(q,0);
        q=Read(p,6,0,false);Want(q,false,0);JumpWitness.Record(q,0);
        m.Land();m.currentAirJumpCount=0;
        q=Read(p,7,0,true);Want(q,true,2);JumpWitness.Record(q,24);
        m.Send(Characters.Movements.Movement.JumpType.DownJump,-1);
        q=Read(p,8,24,false);Want(q,false,2);JumpWitness.Record(q,0);
        p.movement=new Characters.Movements.Movement();
        p.actions=new[]{new Characters.Key{button=Characters.Controllers.Button.Jump,isActiveAndEnabled=true}};
        q=new State{frame=9,unityFrame=19,playerId=2,transformed=true,nativeJump=true};
        JumpWitness.Observe(q,p);
        Check(q.jumpEvidence.epoch==2&&q.jumpEvidence.active==1&&m.Empty(),"rebind");
        Check(q.jumpEvidence.landings==1&&q.jumpEvidence.drops==1&&q.jumpEvidence.airJumps==2&&q.jumpEvidence.falls==1,"unique event");
        JumpWitness.Record(q,0);
        p.movement.Land();
        JumpWitness.Close();
        Check(!JumpWitness.Active&&p.movement.Empty(),"unregister on exit");
        Check(File.ReadAllText(Path.Combine(folder,"jump-fields.txt")).Trim()=="SGJUMP03 unavailable=5,6 support=geometric","channel mask");
        Console.WriteLine("PASS inactive, unknown, jump, hold, double air use, exhausted, drop, rebinding and listener cleanup");
    }
}
