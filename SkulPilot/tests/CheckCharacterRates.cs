// Compile with CharacterRates.cs and no engine assembly.
using System;
using System.IO;
public class Chronometer {public float deltaTime,timeScale,localTimeScale;}
namespace Characters {
    public class CharacterChronometer {public Chronometer master,effect,animation,projectile;}
    public class Character {public CharacterChronometer chronometer;}
}
namespace SkulGym {
    internal static class ThreatTrace {internal static bool Active;}
    public sealed partial class State {
        public int frame,room=1,unityFrame;
        public float dt,unityDt,actorDt;
    }
    public static class CheckCharacterRates {
        static void Need(bool b){if(!b)throw new InvalidDataException("clock case");}
        public static void Main(string[] args){
            var p=new Characters.Character();var s=new State{actorDt=-1};
            CharacterRates.Observe(s,p);Need(s.actorDt==-1);
            ThreatTrace.Active=true;CharacterRates.Open(args[0]);
            CharacterRates.Observe(s,p);Need(s.characterRates.mask==0);CharacterRates.Emit(s);
            s.frame=1;s.unityFrame=1;s.unityDt=s.dt=1f/60;
            p.chronometer=new Characters.CharacterChronometer{
                master=new Chronometer{deltaTime=.005f,timeScale=.3f,localTimeScale=.3f},
                animation=new Chronometer{deltaTime=0,timeScale=0,localTimeScale=0},
                effect=new Chronometer{deltaTime=s.dt,timeScale=1,localTimeScale=1}};
            CharacterRates.Observe(s,p);
            Need(s.characterRates.mask==7&&s.actorDt==.005f);
            CharacterRates.Emit(s);
            p.chronometer.master=null;s.frame++;s.unityFrame++;
            CharacterRates.Observe(s,p);Need(s.characterRates.mask==6&&s.actorDt==0);
            CharacterRates.Emit(s);
            CharacterRates.Close();
            Console.WriteLine("PASS missing, zero, scaled, unscaled and detached clocks");
        }
    }
}
