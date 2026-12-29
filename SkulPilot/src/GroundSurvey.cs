// Private, append-only measurements. No route, key, or damage decision reads these values.
using System;
using System.IO;
using Characters;
using Characters.Projectiles;
using Timer=System.Diagnostics.Stopwatch;
using B=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;

namespace SkulGym {
    internal static class GroundSurvey {
        static RouteCheckpoint requests;
        static StreamWriter cases,commands;
        static BinaryWriter hits;
        static long began,contactCost;
        static int issued,completed,events,omitted;
        static bool pending;
        internal static bool Active {get{return requests!=null;}}
        static StreamWriter Tab(string path,string header){
            var w=new StreamWriter(new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.Read,65536),
                new System.Text.UTF8Encoding(false),65536);
            w.WriteLine(header);
            return w;
        }
        internal static void Start(string dir){
            string enabled=Environment.GetEnvironmentVariable("GYM_SURVEY_ALL");
            if(String.IsNullOrEmpty(enabled))return;
            if(enabled!="observe"||Active||!Walk.JointStudy.Active||!ThreatTrace.Active||
               !Walk.ActionOutcome.Enabled||!LiftStudy.Active||LiftStudy.Apply||
               !NativeSlot.Enabled||!UnityEngine.Application.isBatchMode||
               UnityEngine.SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Null||
               Environment.GetEnvironmentVariable("PILOT_EVIDENCE_ONLY")!="yes"||
               Environment.GetEnvironmentVariable("GYM_NOMINATION")!="control")
                throw new InvalidOperationException("isolated passive observation only");
            issued=completed=events=omitted=0;pending=false;
            contactCost=0;began=Timer.GetTimestamp();
            requests=new RouteCheckpoint(new FileStream(Path.Combine(dir,"all-ground.bin"),
                FileMode.CreateNew,FileAccess.Write,FileShare.Read,65536),RouteCheckpoint.Live);
            cases=Tab(Path.Combine(dir,"solve-visits.tsv"),
                "id\ttick\troom\tversion\tleft\tright\tlastDash\tpaired\tcopyMatch\tvalid\top\ttarget\tcomplete\tdepth\tclone\tcompare\thz");
            commands=Tab(Path.Combine(dir,"guide-commands.tsv"),
                "tick\troom\tversion\tsource\ttarget\top\tage\traw\tafter\theld\tlastDash");
            hits=new BinaryWriter(new FileStream(Path.Combine(dir,"damage-packets.bin"),
                FileMode.CreateNew,FileAccess.Write,FileShare.Read,65536));
            hits.Write(System.Text.Encoding.ASCII.GetBytes("SGDMG001"));hits.Write(Timer.Frequency);
        }
        internal static void Before(State s,int version,ContactPlanner planner,B body,int goal,float gx,D dynamics){
            if(pending)throw new InvalidDataException("nested solve");
            requests.Before(s.frame,s.room,version,planner,body,goal,gx,dynamics);
            issued++;pending=true;
        }
        internal static void After(State s,int version,int dash,bool paired,long clone,long compare,
                                   ContactPlanner actual,ContactPlanner.Plan plan,ContactPlanner again,ContactPlanner.Plan check,
                                   ContactPlanner off,ContactPlanner.Plan other){
            if(!pending)throw new InvalidDataException("missing solve");
            requests.After(actual,plan,again,check,off,other);
            var m=plan.first;
            cases.WriteLine(String.Join("\t",completed++,s.frame,s.room,version,s.wallLeft?1:0,s.wallRight?1:0,
                dash,paired?1:0,plan.Equals(check)?1:0,m.valid?1:0,m.valid?m.edge.op:-1,
                m.valid?m.edge.target:-1,plan.complete?1:0,plan.depth,clone,compare,Timer.Frequency));
            pending=false;
        }
        internal static void Follow(State s,int version,int from,int to,int op,int age,int raw,int after,int dash){
            commands.WriteLine(String.Join("\t",s.frame,s.room,version,from,to,op,age,raw,after,s.held,dash));
        }
        // Record just the fields already populated in the hit callback. In
        // particular do not query calculated properties or roll criticals again.
        internal static void Credit(Damage d,int tick,int reading,int victim,bool received,bool result,double value,double counted){
            if(events>=32768){omitted++;return;}
            long at=Timer.GetTimestamp();
            var actor=d.attacker.character;
            var shot=d.attacker.projectile as Projectile;
            var w=hits;
            w.Write(events++);w.Write(at-began);
            w.Write(tick);w.Write(reading);w.Write(victim);
            w.Write(actor==null?0:actor.GetInstanceID());w.Write(shot==null?0:shot.GetInstanceID());
            w.Write(received?1:0);w.Write(result?1:0);w.Write((int)d.attribute);
            w.Write((int)d.attackType);w.Write((int)d.motionType);
            w.Write(d.canCritical?1:0);w.Write(d.critical?1:0);w.Write((int)d.priority);
            w.Write((double)d.@base);w.Write((double)d.percentMultiplier);w.Write((double)d.multiplier);
            w.Write((double)d.criticalChance);w.Write((double)d.criticalDamageMultiplier);
            w.Write((double)d.criticalDamagePercentMultiplier);w.Write((double)d.extraFixedDamage);
            w.Write((double)d.ignoreDamageReduction);w.Write(value);w.Write(counted);
            w.Write((float)d.hitPoint.x);w.Write((float)d.hitPoint.y);
            contactCost+=Timer.GetTimestamp()-at;
        }
        internal static void Close(){
            if(!Active)return;
            if(pending||issued!=completed)throw new InvalidDataException("partial survey");
            hits.Write(-1);hits.Write(events);hits.Write(omitted);hits.Write(contactCost);
            hits.Dispose();commands.Dispose();cases.Dispose();requests.Dispose();
            requests=null;cases=commands=null;hits=null;
        }
    }
}
