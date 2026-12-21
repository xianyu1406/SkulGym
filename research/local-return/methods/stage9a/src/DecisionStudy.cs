using System;
using System.IO;
using System.IO.Compression;
using Stopwatch=System.Diagnostics.Stopwatch;
using UnityEngine;
namespace SkulGym {
    // Logging is one-way. An action is a proposal until it reaches the issued
    // mask. Input sampling, execution and outcomes are reconstructed separately.
    internal static class DecisionStudy {
        public static readonly string cell=Environment.GetEnvironmentVariable("PILOT_EXPERIMENT")??"base";
        internal static readonly bool classical=cell=="classical";
        internal static readonly bool weight=cell=="weights"||cell=="joint";
        internal static readonly bool gate=cell=="gate"||cell=="joint";
        internal static readonly bool validate=Environment.GetEnvironmentVariable("PILOT_FIT_OBSERVE")=="yes";
        internal static readonly bool log=Environment.GetEnvironmentVariable("PILOT_DECISION_LOG")=="yes";
        const string layout=
            "frame room live ready held sampled pressed action hp cap shield taken damage kills x y "+
            "core clearance recovery guardian clock steer sent defensive threat urgency attacker opening "+
            "raw calibrated short3 short9 short21 exposed9 risk left right geometry trajectory baseCost nextCost "+
            "riskBid guardBid guardThreshold guardExposure guardLanding impactPick impact3 impact9 impact15 impact24 impact36 impact48 "+
            "edgeMiss edgeHarm edgeDelay edgeCharge routeFrom routeTo routeAlt routeChosen "+
            "benefit opportunity source veto credits "+
            "nRisk nForecast nGuard nImpact nTransit usRisk usForecast usGuard usImpact usTransit usPolicy "+
            "intentX intentY dashLength swapCD riskAllowed shieldHold dpsClock wallMs contactBand attackContext guardP6 guardP15 guardP24 guardHp15 guardHp24 plannedGuard hardDelay attackStep nearestHit ghostAge stationary coast actualBody unmeasured targetId useGate scriptFrame projectileCount attackClock";
        static readonly string[] columns=layout.Split(' ');
        static readonly float[] row=new float[columns.Length];
        static readonly byte[] packed=new byte[row.Length*4];
        static readonly long[] micros=new long[5],calls=new long[5];
        static readonly double tickToUs=1000000.0/Stopwatch.Frequency;
        static long began,resetAt;
        static Stream writer;
        static string location;
        static int recorded;
        
        internal static int[] frameCalls=new int[5];
        internal static bool Do(int role){return Components.Neural && ((mask&(1<<role))!=0);}
        static int mask;
        public static void Start(string path){
            Close();
            switch(cell){
                case "base":case "weights":case "gate":case "joint": mask=31;break;
                case "risk-out":mask=30;break;
                case "forecast-out":mask=29;break;
                case "guard-out":mask=27;break;
                case "impact-out":mask=23;break;
                case "transit-out":mask=15;break;
                case "no-neural":case "classical":mask=0;break;
                default:throw new ArgumentException("Unknown study condition");
            }
            if(log && ((mask!=0)!=Components.Neural))throw new InvalidOperationException("Treatment and global setting disagree");
            location=path;recorded=0;Array.Clear(micros,0,5);Array.Clear(calls,0,5);
            resetAt=Stopwatch.GetTimestamp();GuardPrice.Reset();ShadowContact.Reset();
            if(log){
                if(String.IsNullOrEmpty(path)||!BitConverter.IsLittleEndian)throw new InvalidOperationException("No trace folder or unsupported endian");
                string header="{\"format\":1,\"cell\":\""+cell+"\",\"mask\":"+mask+
                    ",\"width\":"+row.Length+",\"frequency\":"+Stopwatch.Frequency+
                    ",\"columns\":\""+layout+"\",\"validation\":"+(validate?"true":"false")+"}";
                File.WriteAllText(Path.Combine(path,"planmeta.json"),header);
                writer=new GZipStream(File.Open(Path.Combine(path,"ledger.bin.gz"),FileMode.CreateNew,FileAccess.Write,FileShare.Read),CompressionMode.Compress);
            }
        }
        public static void Close(){
            if(writer!=null){
                writer.Dispose();writer=null;
                File.WriteAllText(Path.Combine(location,"latency.json"),"{\"frames\":"+recorded+
                    ",\"calls\":["+String.Join(",",Array.ConvertAll(calls,q=>q.ToString()))+
                    "],\"ticks\":["+String.Join(",",Array.ConvertAll(micros,q=>q.ToString()))+"]}");
            }
        }
        public static void Begin(State s){
            began=Stopwatch.GetTimestamp();
            Array.Clear(row,0,row.Length);Array.Clear(frameCalls,0,5);
            for(int i=28;i<=60;i++)row[i]=-1;
            for(int i=87;i<=95;i++)row[i]=-1;
            row[24]=row[25]=-1;
            row[0]=s.frame;row[1]=s.room;
            row[2]=(s.hp>0&&!s.dialogue&&!s.blocked&&!String.IsNullOrEmpty(s.map)?1:0)|
                (s.combat?2:0)|(s.cleared?4:0)|(s.enemyCount>0?8:0)|(s.grounded?16:0)|(s.blocked?32:0)|(s.dialogue?64:0);
            row[3]=(s.dashReady?1:0)|(s.swapReady?2:0)|(s.skill1Ready?4:0)|(s.skill2Ready?8:0)|
                (s.basicReady?16:0)|(s.evasion?32:0)|(s.invulnerability?64:0)|(s.repeatedBasic?128:0);
            row[4]=s.held;row[5]=s.sampled;row[6]=s.pressed;
            row[7]=s.actionType=="Dash"?1:s.actionType=="BasicAttack"||s.actionType=="JumpAttack"?2:
                   s.actionType=="Skill"?3:s.actionType=="Swap"?4:String.IsNullOrEmpty(s.actionType)?0:5;
            row[8]=s.hp;row[9]=s.maxHp;row[10]=s.shield;row[11]=s.taken;row[12]=s.damage;row[13]=s.kills;
            row[14]=s.footX;row[15]=s.footY;row[80]=s.swapCd;
            row[84]=(float)((began-resetAt)*tickToUs/1000.0);
            GuardPrice.See(s);row[65]=GuardPrice.Credit;
        }
        internal static long Enter(){return log?Stopwatch.GetTimestamp():0;}
        internal static void Exit(int role,long stamp){
            if(!log)return;
            long d=Math.Max(0,Stopwatch.GetTimestamp()-stamp);
            micros[role]+=d;calls[role]++;frameCalls[role]++;
            row[66+role]++;row[71+role]+=(float)(d*tickToUs);
        }
        internal static void Target(State s,int i,float dx,float dy,bool valid,bool close,bool facing){
            row[101]=(s.enemyIds!=null&&s.enemyIds.Length>i)?s.enemyIds[i]:0;row[26]=i+1;row[77]=dx;row[78]=dy;
            bool can=(s.basicReady||!s.repeatedBasic||s.skill1Ready||s.skill2Ready);
            bool free=s.actionType!="Dash"&&s.actionType!="Swap"&&
                (!(s.actionType=="Skill"||s.actionType=="BasicAttack"||s.actionType=="JumpAttack")||s.motionTime>.68f);
            row[27]=(valid && close && facing && can && free&&!s.evasion&&s.hp>0&&!s.blocked&&!s.dialogue)?1:0;
            row[86]=(valid?1:0)|(close?2:0)|(facing?4:0)|(can?8:0)|(free?16:0);
        }
        internal static void Physical(bool danger,float delay){row[24]=danger?1:0;row[25]=delay;}
        internal static void Instant(float instant,float cal,float combined){row[28]=instant;row[29]=cal;row[34]=combined;}
        internal static void Forecast(float[] p){for(int i=0;i<4;i++)row[30+i]=p[i];}
        internal static void Sides(float left,float right){row[35]=left;row[36]=right;}
        internal static void Escape(int key,float standing,float selected,float eta){
            row[37]=eta>14?-1:key;row[38]=key;row[39]=standing;row[40]=selected;row[85]=eta;
        }
        internal static bool Direct(State s,int proposal,float risk,float cost){
            row[41]=proposal;
            bool yes=GuardPrice.Admit(s,risk,cost,row[27]>0,proposal);
            row[81]=yes?1:0;
            if(yes)row[63]=1;
            return yes;
        }
        internal static void Protection(float score,float threshold,float[] output){
            for(int i=0;i<5;i++)row[87+i]=output[i];
            row[42]=0;row[43]=threshold;row[44]=score;
        }
        internal static bool Guard(State s,int initial,int proposed,float loss,float landing){
            row[42]=proposed;row[45]=landing;
            bool yes=GuardPrice.Admit(s,Math.Min(1,loss/Math.Max(1,GuardPrice.Strike)),landing,row[27]>0||(initial&(64|128|256|1024))!=0,proposed);
            if(yes)row[63]=2;
            return yes;
        }
        internal static void Clock(float[] curve,int span){
            row[46]=0;row[47]=curve[3];row[48]=curve[9];row[49]=curve[15];
            row[50]=curve[24];row[51]=curve[36];row[52]=curve[48];row[79]=span;
        }
        internal static void Offset(int v){row[46]=v;}
        internal static void Edge(float miss,float harm,float delay,float cost){
            if(row[53]>=0)return;
            row[53]=miss;row[54]=harm;row[55]=delay;row[56]=cost;
        }
        internal static bool ReadPath(int f){return log&&f%12==0&&row[57]<0;}
        internal static void PathChoice(int from,int goal,int other,int result){
            row[57]=from;row[58]=goal;row[59]=other;row[60]=result;
        }
        internal static void Price(float gain,float time,bool veto,float shield,float income){
            row[61]=gain;row[62]=time;row[82]=shield;row[83]=income;
            if(veto)row[64]=1;
        }
        internal static void UseGate(int flag){row[102]=flag;}
        internal static void Stage(int index,int key){row[16+index]=key;}
        internal static void Signals(State s){
            row[92]=s.expectedStrike;row[93]=s.forecastDelay;row[94]=s.predictedLock;row[95]=s.impactOffset;
        }
        internal static void Commit(State s,int sent,bool defense){
            GuardPrice.Issue(s,sent);
            if(!log)return;
            row[22]=sent;row[23]=defense?1:0;
            row[103]=Time.frameCount;row[104]=s.projectileCount;row[105]=s.motionTime;
            ShadowContact.Mark(s,sent,row);
            row[76]=(float)((Stopwatch.GetTimestamp()-began)*tickToUs);
            if(recorded!=s.frame)throw new InvalidOperationException("nonconsecutive ledger");
            Buffer.BlockCopy(row,0,packed,0,packed.Length);
            writer.Write(packed,0,packed.Length);recorded++;
        }
    }
}
