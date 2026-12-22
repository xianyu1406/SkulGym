// Additive timing observer for an isolated development build. No engine replacement.
using System;
using System.IO;
using System.Text;
using System.Reflection;
using System.IO.Compression;
using Stopwatch=System.Diagnostics.Stopwatch;
using UnityEngine;
using Data;
using Level;

namespace SkulGym {
    internal static class Bench {
        const string columns="tick unity room fixed mask proposed held sampled pressed released bind unityNext fixedNext roomNext "+
           "total observe decide record agentTotal allocA allocB allocC allocD gc0 gc1 gc2 delta unscaled fixedDt speed "+
           "setup player refresh selectActors actorState selectBullets threat bulletState props worldProps scene sceneScan "+
           "core postPlan ledger evidence inputRead overhead gcBytes monoBytes stamp endstamp "+
           "px py vx vy hp hpmax floor damage taken kills bosses gold bone seed "+
           "risk9 contact cooldown enemy objects bullets readerr rawClock actualFixedTime endOverhead randomA randomB randomC randomD";
        static readonly double[] row=new double[columns.Split(' ').Length];
        static readonly byte[] data=new byte[8*row.Length];
        static FileStream output;
        static StreamWriter raw;
        static readonly string mode=Environment.GetEnvironmentVariable("LAB_MODE")??"auto";
        static readonly string root=Environment.GetEnvironmentVariable("PILOT_LOG");
        static readonly bool full=mode=="auto"||mode=="full"||mode=="learn";
        internal static readonly bool play=mode=="auto"||mode=="learn";
        internal static readonly bool read=play || mode=="plan" || mode=="read" || mode=="full" || mode=="witness" || mode=="capture";
        internal static readonly bool plan=play||mode=="plan"||mode=="full";
        internal static readonly bool record=full;
        static readonly bool verbose=mode=="witness"||Environment.GetEnvironmentVariable("LAB_JSON")=="1";
        static readonly bool native=Environment.GetEnvironmentVariable("LAB_BODY")!="0";
        static readonly bool rng=Environment.GetEnvironmentVariable("LAB_RANDOM")=="1";
        static readonly bool split=Environment.GetEnvironmentVariable("LAB_DETAIL")=="1";
        static readonly bool active=Environment.GetEnvironmentVariable("LAB_RECORD")!="0";
        static readonly double us=1000000.0/Stopwatch.Frequency;
        static Func<long> allocated;
        static bool valid;
        static long first,prior,started,last,lastAlloc;
        internal static long physics=0;
        static int stream=-1,frames;
        static int[] tape;
        static FieldInfo[] randomFields;

        static long Alloc(){return allocated==null ? 0:allocated();}
        static long Now(){return Stopwatch.GetTimestamp();}
        internal static void Release(){
            LoopProbe.End();
            if(output!=null){output.Flush();output.Dispose();output=null;}
            if(raw!=null){raw.Dispose();raw=null;}
            valid=false;
        }
        internal static void Prepare(){
            Release();
            if(String.IsNullOrEmpty(root)||!Application.isBatchMode)throw new InvalidOperationException("lab headless only");
            if(!play){
                var b=File.ReadAllBytes(Environment.GetEnvironmentVariable("LAB_TAPE"));
                if(b.Length%4!=0||b.Length>4800000||b.Length==0)throw new InvalidDataException("input count");
                tape=new int[b.Length/4];Buffer.BlockCopy(b,0,tape,0,b.Length);
                foreach(int key in tape)if(key<0||key>=262144||(key&3)==3||(key&12)==12)throw new InvalidDataException("illegal command");
            }
            if(split){
                var method=typeof(GC).GetMethod("GetAllocatedBytesForCurrentThread",new Type[0]);
                if(method!=null){
                    allocated=(Func<long>)Delegate.CreateDelegate(typeof(Func<long>),method);
                    try{allocated();}catch{allocated=null;}
                }
            }
            if(rng){
                randomFields=typeof(UnityEngine.Random.State).GetFields(BindingFlags.NonPublic|BindingFlags.Instance|BindingFlags.Public);
                if(randomFields.Length!=4)throw new InvalidOperationException("unknown Random.State");
                Array.Sort(randomFields,(a,b)=>String.CompareOrdinal(a.Name,b.Name));
            }
            stream++;LoopProbe.Start(root,stream);frames=0;prior=first=0;
            string file="meter-"+stream.ToString("D3");
            if(active)output=new FileStream(Path.Combine(root,file+".f64"),FileMode.CreateNew,FileAccess.Write,FileShare.Read,1048576);
            if(verbose)raw=new StreamWriter(new GZipStream(new FileStream(Path.Combine(root,file+".jsonl.gz"),FileMode.CreateNew,FileAccess.Write,FileShare.Read,262144),CompressionMode.Compress),new UTF8Encoding(false),65536);
            int workerCount=-1;
            var worker=typeof(UnityEngine.Application).Assembly.GetType("Unity.Jobs.LowLevel.Unsafe.JobsUtility");
            if(worker!=null){
                var pi=worker.GetProperty("JobWorkerCount",BindingFlags.Public|BindingFlags.Static);
                if(pi!=null)workerCount=(int)pi.GetValue(null,null);
            }
            File.WriteAllLines(Path.Combine(root,file+".layout"),new string[]{
                columns,Stopwatch.Frequency.ToString(),Application.unityVersion,SystemInfo.graphicsDeviceType.ToString(),mode,
                allocated==null?"alloc-unavailable":"alloc-byte",workerCount.ToString(),QualitySettings.vSyncCount.ToString(),
                Time.captureFramerate.ToString(),Application.targetFrameRate.ToString(),native.ToString(),rng.ToString(),split.ToString()});
        }
        internal static int Input(int i,int proposed){return play?proposed:tape[i];}
        internal static void Begin(int tick,int room){
            if(tick==0)LoopProbe.Arm();
            if(tick!=frames || valid)throw new InvalidOperationException("missing input observation");
            if(!active)return;
            long begin=Now();
            first=first==0?begin:first;started=begin;valid=true;
            Array.Clear(row,0,row.Length);
            row[0]=tick;row[1]=Time.frameCount;row[2]=room;row[3]=physics;
            row[26]=Time.deltaTime;row[27]=Time.unscaledDeltaTime;row[28]=Time.fixedDeltaTime;row[29]=Time.timeScale;
            row[50]=begin-first;row[48]=row[49]=-1;
            if(split){
                row[23]=GC.CollectionCount(0);row[24]=GC.CollectionCount(1);row[25]=GC.CollectionCount(2);
                if(tick%128==0){
                    row[48]=GC.GetTotalMemory(false);
                    row[49]=UnityEngine.Profiling.Profiler.GetMonoUsedSizeLong();
                }
            }
            row[73]=Time.realtimeSinceStartup;row[74]=Time.fixedTime;
            if(rng){
                object rand=UnityEngine.Random.state;
                for(int k=0;k<4;k++)row[76+k]=Convert.ToDouble(randomFields[k].GetValue(rand));
            }
            lastAlloc=Alloc();last=Now();row[47]=(last-begin)*us;prior=last;
        }
        internal static void Mark(int i){
            if(!valid||!split)return;long t=Now();row[i]+=(t-prior)*us;prior=t;
        }
        internal static void Sensors(State s){
            if(!valid)return;
            long t=Now(),n=Alloc();row[15]=(t-last)*us;row[19]=n-lastAlloc;
            if(raw!=null)raw.WriteLine(JsonUtility.ToJson(s));
            row[66]=s.harm9;row[67]=s.expectedStrike;row[68]=s.dashCd;row[69]=s.enemyCount;row[70]=s.objectCount;
            row[71]=s.projectileCount;row[72]=String.IsNullOrEmpty(s.sensorError)?0:1;
            lastAlloc=Alloc();prior=last=Now();
        }
        internal static void Plan(State s){
            if(!valid)return;
            long t=Now(),n=Alloc();row[16]=(t-last)*us;row[20]=n-lastAlloc;
            row[66]=s.harm9;row[67]=s.expectedStrike;
            prior=last=t;lastAlloc=n;
        }
        internal static void Issued(int sent,int predicted){
            if(!valid)return;
            long t=Now(),n=Alloc();row[4]=sent;row[5]=predicted;
            if(record){row[17]=(t-last)*us;row[21]=n-lastAlloc;}
            row[18]=(t-started)*us;last=t;lastAlloc=n;
        }
        internal static void Advanced(int t,int room,LevelManager level){
            frames++;
            if(!active)return;
            long end=Now();
            if(!valid||frames!=t)throw new InvalidOperationException("missing real game update");
            row[6]=Bridge.held;row[7]=Bridge.sampled;row[8]=Bridge.pressed;row[9]=Bridge.released;row[10]=Bridge.bindFrame;
            row[11]=Time.frameCount;row[12]=physics;row[13]=room;
            row[14]=(end-started)*us;row[22]=Alloc()-lastAlloc;
            row[51]=end-first;
            if(native){
                var p=level.player;
                if(p!=null){
                    var x=p.transform.position;row[52]=x.x;row[53]=x.y;
                    row[54]=p.movement.velocity.x;row[55]=p.movement.verticalVelocity;
                    row[56]=p.health.currentHealth;row[57]=p.health.maximumHealth;row[58]=p.movement.isGrounded?1:0;
                }else row[56]=-1;
                row[59]=GameData.Progress.totalDamage;row[60]=GameData.Progress.totalTakingDamage;
                row[61]=GameData.Progress.kills;row[62]=GameData.Progress.bossKills;row[63]=GameData.Currency.gold.balance;
                row[64]=GameData.Currency.bone.balance;row[65]=GameData.Save.instance.randomSeed;
            }
            row[75]=(Now()-end)*us;
            Buffer.BlockCopy(row,0,data,0,data.Length);output.Write(data,0,data.Length);valid=false;
        }
    }
}
