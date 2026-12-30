using System;
using System.IO;
using System.Globalization;
using Timer=System.Diagnostics.Stopwatch;

namespace SkulGym {
    public sealed partial class State {
        // Only the existing sensor adapter writes these local, transient IDs.
        internal int[] observedBoxes;
        internal int observedSource;
    }
    // Private observation only. No new model calls, user inputs or engine
    // updates. A second isolated geometry collector has no control path.
    internal static class ThreatTrace {
        static readonly EscapePlan geometry=new EscapePlan();
        static readonly JointHorizon copy=new JointHorizon();
        static BinaryWriter writer,availability;
        static StreamWriter impacts;
        static int current,last,frames,events,headCalls,sideCalls,baseCalls,skillCalls,tradeCalls;
        static int earlySkills,earlyTrades,passes,operation,readCycle;
        static int requested,defense;
        static long origin,total;
        static float exposure,threshold;
        static int detached;
        internal static int PreviousTick {get{return last;}}
        internal static int Reading {get{return readCycle;}}
        internal static bool Active{get{return writer!=null;}}
        static string F(double v){return v.ToString("R",CultureInfo.InvariantCulture);}
        static int Bit(bool value,int bit){return value?1<<bit:0;}
        internal static void Start(string folder,string mode){
            string key=Environment.GetEnvironmentVariable("GYM_THREAT_TRACE");
            if(String.IsNullOrEmpty(key))return;
            if(Active||key!="observe"||mode!="control"||!NativeSlot.Enabled||!UnityEngine.Application.isBatchMode||
                UnityEngine.SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Null||
                !Walk.JointStudy.Active||Environment.GetEnvironmentVariable("PILOT_EVIDENCE_ONLY")!="yes")
                throw new InvalidOperationException("private threat measurement");
            geometry.Reset();last=current=-1;frames=events=detached=0;
            origin=Timer.GetTimestamp();total=0;
            writer=new BinaryWriter(new FileStream(Path.Combine(folder,"threat-inputs.bin"),FileMode.CreateNew,FileAccess.Write,FileShare.Read,65536));
            writer.Write(System.Text.Encoding.ASCII.GetBytes("SGTHRT01"));writer.Write(Timer.Frequency);
            impacts=new StreamWriter(new FileStream(Path.Combine(folder,"hurt-receipts.tsv"),FileMode.CreateNew,FileAccess.Write,FileShare.Read,16384));
            impacts.WriteLine("number\twhen\tlast\treading\towner\tprojectile\tamount\tresult");
            availability=new BinaryWriter(new FileStream(Path.Combine(folder,"availability.bin"),FileMode.CreateNew,FileAccess.Write,FileShare.Read,65536));
            availability.Write(System.Text.Encoding.ASCII.GetBytes("SGREADY1"));
            StageSignals.StartObservation(folder);
            JumpWitness.Open(folder);
            CharacterRates.Open(folder);
        }
        internal static void Begin(int tick){
            if(!Active)return;
            if(tick!=last+1)throw new InvalidOperationException("nonconsecutive threat input");
            current=tick;readCycle=1;
            headCalls=sideCalls=baseCalls=skillCalls=tradeCalls=earlySkills=earlyTrades=passes=operation=0;
            exposure=threshold=0;requested=defense=-1;
        }
        static bool Bound(State s){
            if(!Active)return false;
            if(s.frame!=current||readCycle==0){detached++;return false;}
            return true;
        }
        internal static void Sequence(State s,bool primary){
            if(!Bound(s))return;
            if(primary)headCalls++;else sideCalls++;
        }
        internal static void Base(State s){if(Bound(s))baseCalls++;}
        internal static void Skill(State s){
            if(!Bound(s))return;
            skillCalls++;if(headCalls==0)earlySkills++;
        }
        internal static void Trade(State s){
            if(!Bound(s))return;
            tradeCalls++;if(headCalls==0)earlyTrades++;
        }
        internal static void Price(State s,int key,float now,float limit){
            if(!Bound(s))return;
            passes++;requested=key;exposure=now;threshold=limit;
        }
        internal static void Moving(State s,bool forecast,bool other,int lastDodge,int tick){
            if(!Bound(s))return;
            operation=1+Bit(forecast,1)+Bit(other,2);
            defense=tick-lastDodge;
        }
        internal static void Received(int owner,int projectile,double amount,bool result){
            if(!Active)return;
            long t=Timer.GetTimestamp();
            impacts.WriteLine(String.Join("\t",++events,t-origin,last,readCycle,owner,projectile,F(amount),result?1:0));
            total+=Timer.GetTimestamp()-t;
        }
        internal static void Frame(State s,int command,int earlier,int updated){
            if(!Active)return;
            if(current!=s.frame||current!=frames||readCycle!=1)throw new InvalidOperationException("trace order");
            long before=Timer.GetTimestamp();
            copy.Clear();
            bool seen=s.hasCollider&&s.bodyHeight>.2f&&s.halfWidth>.04f&&s.sampled==262143&&
                !s.blocked&&!s.dialogue&&s.hp>0;
            bool collected=seen&&geometry.Exposures(s,copy);
            var w=writer;
            w.Write(current);w.Write(s.room);w.Write(s.unityFrame);w.Write(s.sampled);w.Write(s.held);w.Write(command);
            w.Write(Bit(seen,0)|Bit(s.grounded,1)|Bit(s.dashReady,2)|Bit(s.evasion,3)|Bit(s.invulnerability,4)|
                Bit(s.blocked,5)|Bit(s.dialogue,6)|Bit(s.transformed,7)|Bit(s.hasCollider,8)|Bit(s.nativeJump,9)|
                Bit(collected,10)|Bit(s.swapReady,11)|Bit(s.wallLeft,12)|Bit(s.wallRight,13)|Bit(s.ceiling,14)|
                Bit(s.projectiles!=null,15)|Bit(s.fists!=null,16)|Bit(s.hasInvulnerability,17));
            w.Write(s.facing);w.Write(s.airJumpCount);w.Write(s.playerId);
            w.Write(s.x);w.Write(s.y);w.Write(s.footX);w.Write(s.footY);w.Write(s.vx);w.Write(s.vy);w.Write(s.halfWidth);w.Write(s.bodyHeight);
            w.Write(s.hp);w.Write(s.maxHp);w.Write(s.shield);w.Write(s.taken);w.Write(s.dt);w.Write(s.unityDt);w.Write(s.actorDt);
            w.Write(headCalls);w.Write(sideCalls);w.Write(baseCalls);w.Write(skillCalls);w.Write(tradeCalls);
            w.Write(earlySkills);w.Write(earlyTrades);w.Write(passes);w.Write(requested);w.Write(operation);w.Write(defense);
            w.Write(s.harm3);w.Write(s.harm9);w.Write(s.harm21);w.Write(s.exposed9);w.Write(s.legacyRisk);
            w.Write(s.risk);w.Write(s.adaptedRisk);w.Write(s.policyRisk);w.Write(exposure);w.Write(threshold);
            int enemies=s.enemyCount,shots=s.projectileCount,boxes=s.fists==null?0:s.fists.Length/7;
            if((enemies>0&&(s.enemyIds==null||s.enemies==null||s.enemyBoxes==null||
                    s.enemies.Length!=enemies*13||s.enemyIds.Length!=enemies||s.enemyBoxes.Length!=enemies*4))||
               (shots>0&&(s.projectiles==null||s.projectileIds==null||s.orbSizes==null||
                    s.projectiles.Length!=shots*6||s.projectileIds.Length!=shots||s.orbSizes.Length!=shots*2))||
               (boxes>0&&(boxes*7!=s.fists.Length||s.observedBoxes==null||s.observedBoxes.Length!=boxes||s.attackNames.Length!=boxes)))
                throw new InvalidOperationException("source counts");
            w.Write(enemies);w.Write(shots);w.Write(boxes);w.Write(collected?copy.hazardCount:0);
            w.Write(s.observedSource);
            for(int i=0;i<enemies;i++){
                w.Write(s.enemyIds[i]);
                for(int k=0;k<13;k++)w.Write(s.enemies[i*13+k]);
                for(int k=0;k<4;k++)w.Write(s.enemyBoxes[i*4+k]);
            }
            for(int i=0;i<shots;i++){
                w.Write(s.projectileIds[i]);
                for(int k=0;k<6;k++)w.Write(s.projectiles[i*6+k]);
                w.Write(s.orbSizes[i*2]);w.Write(s.orbSizes[i*2+1]);
            }
            for(int i=0;i<boxes;i++){
                w.Write(s.observedBoxes[i]);w.Write(s.attackNames[i]=="sweep"?1:0);
                for(int k=0;k<7;k++)w.Write(s.fists[i*7+k]);
            }
            if(collected)for(int i=0;i<copy.hazardCount;i++){
                var a=copy.hazards[i];
                w.Write(a.x);w.Write(a.y);w.Write(a.vx);w.Write(a.vy);w.Write(a.w);w.Write(a.h);
                w.Write(a.amount);w.Write(a.ux);w.Write(a.uy);w.Write(a.rx);w.Write(a.ry);
                w.Write(a.start);w.Write(a.end);
            }
            var z=availability;
            z.Write(current);
            z.Write(Bit(s.hasDash,0)|Bit(s.dashReady,1)|Bit(s.swapReady,2)|Bit(s.evasion,3)|Bit(s.invulnerability,4)|
                Bit(s.hasMotion,5)|Bit(s.skill1Ready,6)|Bit(s.skill2Ready,7)|Bit(s.hasEssence,8)|Bit(s.basicReady,9)|Bit(s.repeatedBasic,10));
            z.Write(earlier);z.Write(updated);
            z.Write(s.dashCd);z.Write(s.swapCd);z.Write(s.motionTime);z.Write(s.skill1Cd);z.Write(s.skill2Cd);z.Write(s.essenceCd);
            z.Write(s.actionType??"");
            readCycle=0;last=current;frames++;
            long elapsed=Timer.GetTimestamp()-before;
            total+=elapsed;w.Write(elapsed);
            JumpWitness.Record(s,command);
            Walk.FlightReport.Observe(s.frame,s.room,command,copy,collected);
            CharacterRates.Emit(s);
            if(w.BaseStream.Position>256L*1024*1024)throw new InvalidOperationException("measurement budget");
        }
        internal static void Close(){
            if(!Active)return;
            CharacterRates.Close();
            JumpWitness.Close();
            writer.Write(-1);writer.Write(frames);writer.Write(events);writer.Write(detached);writer.Write(total);
            availability.Write(-1);availability.Write(frames);availability.Dispose();availability=null;
            writer.Dispose();writer=null;impacts.Dispose();impacts=null;
        }
    }
}
