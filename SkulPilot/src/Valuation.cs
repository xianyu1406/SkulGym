using System;
using System.Collections.Generic;
using System.Linq;
using System.IO;
using UnityEngine;
namespace SkulGym {
    // Utility is an explicitly heuristic preference, not a win probability.
    internal static partial class Pilot {
        [Serializable] internal class Bid {
            public int id,index,price,replace=-1;
            public float value,marginal,combo,travel,empirical,itemStat;
            public string observedStats;
            public string action,kind,offer,reason,currency,extra;
            public bool discard,switchFirst;
        }
        [Serializable] internal class Deliberation {
            public int frame,room,gold,quartz,hearts,bones,foodReserve,wins;
            public float shield;
            public float hp,maxHp;
            public string map,chosen,skull,backup;
            public string[] items,slots,upgrades;
            [NonSerialized] public Bid[] bids;
        }
        static string[] names={"None","Antique","Arms","Artifact","Bone","Brave","FairyTale","Duel","Fortress","Arson","Execution","Strike","Manatech","Soar","Relic","Heirloom","Mutation","Chase","ManaCycle","Misfortune","AbsoluteZero","Spoils","Brawl","SunAndMoon","Rapidity","Revenge","Poisoning","ExcessiveBleeding","Wisdom","Masterpiece","HiddenBlade","Heritage","Treasure","Dizziness","Omen","Sin","Mystery"};
        static int[][] levels=new int[37][];
        static int[] bonus=new int[37];
        static Dictionary<string,int> which=Enumerable.Range(0,37).ToDictionary(k=>names[k]);
        static int Idx(string s){int n;return s!=null&&which.TryGetValue(s,out n)?n:0;}
        static void SnapshotStats(State s){
            if(s.inscriptions==null||s.inscriptions.Length==0)return;
            Array.Clear(bonus,0,bonus.Length);
            foreach(var row in s.inscriptions){
                var f=row.Split('|');int key=Idx(f[0]);
                bonus[key]=Int32.Parse(f[2]);
                if(levels[key]==null)levels[key]=Array.ConvertAll(f[4].Split(','),int.Parse);
            }
        }
        static int Grade(string rank){return rank=="Legendary"?3:rank=="Unique"?2:rank=="Rare"?1:0;}
        // Only immutable text is cached. The owner exists on one thread for
        // one historical appraisal. The calculation still traverses all builds.
        sealed class TextMemo {
            readonly Dictionary<string,Dictionary<string,bool>> values=new Dictionary<string,Dictionary<string,bool>>(StringComparer.Ordinal);
            int size;
            internal bool Check(string text,string terms){
                Dictionary<string,bool> group;bool answer;
                if(text==null||terms==null)return OriginalTermTest(text,terms);
                if(values.TryGetValue(text,out group)&&group.TryGetValue(terms,out answer)){
#if MEASURE_APPRAISAL
                    if(auditMemo){
                        verifiedHits++;
                        if(answer!=OriginalTermTest(text,terms))throw new InvalidDataException("predicate disagreement");
                    }
#endif
                    return answer;
                }
                answer=OriginalTermTest(text,terms);
                if(size<4096){
                    if(group==null)values.Add(text,group=new Dictionary<string,bool>(StringComparer.Ordinal));
                    group.Add(terms,answer);size++;
                }
                return answer;
            }
        }
        [ThreadStatic] static TextMemo withinPrice;
#if MEASURE_APPRAISAL
        static bool auditMemo;
        static long verifiedHits;
#endif
        static bool Any(string str,string terms){
            var table=withinPrice;
            return table!=null?table.Check(str,terms):OriginalTermTest(str,terms);
        }
        static bool OriginalTermTest(string str,string terms){
            foreach(var term in terms.Split(' '))if(Has(str,term))return true;return false;
        }
        static float Magic(string skull){
            if(Any(skull,"Alchemist Archlich DarkPaladin Water AquaSkull Wizard Frost Glacial Ice Bomb Gambler Magic Mummy Warlock Lich Slave GraveDigger LivingArmor RockStar GreatWarlock Reaper"))return .93f;
            if(Any(skull,"Ghoul Shield Spear Sword werewolf Warrior Minotaur Fighter Berserker Soldier Samurai King Pike Ninja Yaksha Hercules"))return .08f;
            return .5f;
        }
        static float SkullValue(string n,string rank,string skills,State s){
            if(String.IsNullOrEmpty(n))return 0;
            float score=18+Grade(rank)*15;
            if(Has(n,"Ghoul"))score+=48+(Grade(rank)>=2?48:0);
            else if(Any(n,"Shield Glacial Bomber BombSkul"))score+=35;
            else if(Any(n,"Werewolf Berserker Fighter Water AquaSkull Alchemist Lich Reaper Prisoner DemonKing Minotaurus RockStar"))score+=28;
            else if(Any(n,"Spear Warrior Genie Sword EntSkul DarkPaladin"))score+=20;
            else if(Any(n,"Mummy Gargoyle Hunter GraveDigger"))score-=10;
            else if(n=="Skul")score-=3;
            if(Any(skills,"Kaboom Explode Suction BigChop Hunt Freeze Iceberg Parry"))score+=9;
            float m=Magic(n);
            foreach(string item in s.slots){
                if(Any(item,"|Brave| |Arms|"))score+=(1-m)*4;
                if(Any(item,"|Wisdom| |Artifact|"))score+=m*4;
                if(Has(n,"Ghoul")&&Any(item,"|Antique| |Relic| |Revenge|"))score+=4;
                if(Has(n,"Spear")&&Has(item,"|Chase|"))score+=7;
                if(Has(n,"Shield")&&Has(item,"|Fortress|"))score+=9;
                if(Has(n,"Glacial")&&Has(item,"|AbsoluteZero|"))score+=8;
            }
            return score+Performance.Value(n);
        }
        // A zero revival counter alone does not establish that the witch talent exists.
        static float SpareLife(State s){
            if(s.revives>0)return 0;
            return s.traits!=null&&s.traits.Length==12?s.traits[7]*.30f:.6f;
        }
        static float Pair(State s,string a,string ar,string sa,string b,string br,string sb){
            float v=SkullValue(a,ar,sa,s),u=SkullValue(b,br,sb,s);
            float value=Math.Max(v,u)+.55f*Math.Min(v,u)+.62f*Evidence.Partners(a,ar,b,br);
            if(String.IsNullOrEmpty(b))return value;
            if(!String.IsNullOrEmpty(a)&&a==b)value-=14;
            value+=11*(1-Math.Abs(Magic(a)-Magic(b)));
            if(Any(a,"Shield Glacial BombSkul")||Any(b,"Shield Glacial BombSkul"))value+=22-15*SpareLife(s);
            if(Has(a,"Ghoul")||Has(b,"Ghoul"))value+=15;
            return value;
        }
        internal class Piece {
            public string name,rank;
            public int a,b;
            public float direct,evidence,stat,sustained;
            public Piece(string[] f,int offset,float m,State s,int sample=-1){
                name=f[offset];rank=f[offset+3];sustained=Consequences.Fraction(name);
                a=Idx(f[offset+1]);b=Idx(f[offset+2]);
                int g=Grade(rank);
                evidence=Evidence.Gear(name,g);
                direct=10+7*g+(g==3?7:0);
                if(name=="TheRing")direct+=65;
                if(Any(name,"DimLightDarkQuartz RecoveryRoot RejuvenatingRoot ElderEntsGratitude KnightsDetermination DeterminationOfKnight GoldenIncenseBurner"))direct+=33;
                if(Any(name,"RecoveryRoot RejuvenatingRoot"))direct+=s.difficulty>=0?25:13;
                if(Any(name,"BasicCarleonArmor BerserkersGlove VampiresTooth ClericsVeil PrayerBeforeMeal DecayedHeart OldCross"))direct+=12;
                if(Any(name,"Afterimage BasicCarleonSword ExecutionAxe GiantAxe RageClaw GoldenSword KendoStick JagamonsThorn PainAndDespair CrownOfThorns GunpowderSword PotOfGreed"))direct+=17*(1.1f-m);
                if(Any(name,"BasicCarleonStaff MagesNecklace RitualStaff NetherManaSuppressor Demonomicon MagicPocketWatch"))direct+=19*(m+.18f);
                if(Any(name,"WindArmor AccelerationSword AttendantsPauldron PrincesBox Necromancer InfiniteBone"))direct+=12;
                if(Any(name,"ClericBible ClericsBible ChosenCleric PriestStaff PassedDownScabbard"))direct+=26;
                if(Any(name,"PotOfGreed HopeSlasher ManaBone MasterFighter UnknownKing HeroCirclet HandOfGlory"))direct+=27;
                if(Any(name,"DeathShadowSpirit GnomeEarthSpirit"))direct+=9;
                if(Any(name,"BasicCarleonBow BrokenDagger") && m>.7f)direct-=4;
                if(a==34||b==34)direct-=200;
                stat=sample>=0?HistoricalBonus(name,sample):ItemStats.Value(s,name,m);
                direct+=.72f*stat;
            }
        }
        internal class Kit {
            internal State s;
            internal float m;
            internal bool heavy,gh,ice,pike,shield;
            internal Piece[] pieces=new Piece[9];
            internal int[] count=new int[37];
            internal int len;
            internal float baseScore;internal float[] affinity;
            BuildValue.Context effects;
            internal int chapter;
            internal Kit(State state,bool live=true,int sample=-1){
                s=state;chapter=Chapter(s);string both=s.skull+" "+s.nextSkull;
                gh=Has(both,"Ghoul");ice=Has(both,"Glacial");
                pike=Any(both,"Spear Pike");shield=Has(both,"Shield");heavy=gh||shield||s.category=="Power";
                m=gh?.15f:shield?.22f:(String.IsNullOrEmpty(s.nextSkull)?Magic(s.skull):(Magic(s.skull)+Magic(s.nextSkull))*.5f);
                if(live){
                    Array.Copy(bonus,count,37);
                    m=.38f*m+.62f*Performance.Share(s.skull,s.nextSkull,m);
                }
                for(int j=0;j<s.slots.Length && j<9;j++){
                    if(String.IsNullOrEmpty(s.slots[j]))continue;
                    var f=s.slots[j].Split('|');if(f.Length<4)continue;
                    pieces[j]=new Piece(f,0,m,s,sample);len++;
                    count[pieces[j].a]++;count[pieces[j].b]++;
                }
                if(live&&sample<0)effects=ItemStats.Context(s,pieces,m);
                affinity=Evidence.Affinities(s);
                baseScore=Score();
            }
            internal float KeyValue(int k,int num){
                if(k<=0||num<=0)return 0;
                int step=StepFor(k,num);
                float w=0,z=0,initial=3;
                switch(k){
                    case 1: w=40;z=44;initial=14;break;
                    case 2: w=29*(1.2f-m);z=w*.72f;initial=w*.24f;break;
                    case 3: w=29*(.2f+m);z=w*.72f;initial=w*.24f;break;
                    case 4:w=12;break;
                    case 5:w=49*(1.17f-m);z=w*.85f;initial=w*.33f;break;
                    case 6:w=42;z=76;initial=9;break;
                    case 7:w=23;z=19;break;
                    case 8:w=shield?61:31;z=shield?45:19;initial=11;break;
                    case 9:case 26:case 27:case 33:w=4;z=12;break;
                    case 10:w=16;z=22;break;
                    case 11:w=18;z=24;break;
                    case 12:w=7;z=8;break;
                    case 13:w=5;z=3;break;
                    case 14:w=gh||count[25]>=2?48:22;z=gh?70:35;initial=11;break;
                    case 15:w=37;z=16;initial=9;break;
                    case 16:w=gh?5:16;z=15;break;
                    case 17:w=pike?60:13;z=pike?44:10;initial=pike?18:2;break;
                    case 18:w=17;z=21;break;
                    case 19:w=16;z=17;break;
                    case 20:w=ice?11:6;z=ice?28:10;break;
                    case 21:w=chapter<=2?21:6;break;
                    case 22:w=16;z=16;break;
                    case 23:w=35;break;
                    case 24:w=heavy?19:26;z=18;break;
                    case 25:w=175;z=19;initial=46;break;
                    case 28:w=49*(m+.17f);z=w*.85f;initial=w*.33f;break;
                    case 29:w=31;z=42;initial=7;break;
                    case 30:w=15;z=20;break;
                    case 31:w=s.hasEssence?15:4;z=19;break;
                    case 32:w=chapter<4?43:15;z=chapter<4?50:19;initial=chapter<4?13:3;break;
                    case 34:return -100*num;
                    case 35:w=22;break;
                    default:w=12;z=14;break;
                }
                return initial+(step>0?w:0)+(step>1?z*(step-1):0)+(step==0 && num>1?3*num:0);
            }
            internal float Score(){
                float sum=0;
                float retained=1;
                foreach(var a in pieces)if(a!=null){sum+=a.direct;retained=Math.Min(retained,a.sustained);}
                sum+=Consequences.UtilityAmount(retained,SpareLife(s));
                for(int j=1;j<count.Length;j++)sum+=KeyValue(j,count[j]);
                return sum+Evidence.Score(this)+(effects==null?0:effects.Delta(pieces));
            }
            internal float EvidenceDelta(Piece option,int slot){
                if(slot<0||!Evidence.active)return 0;
                float before=Evidence.Score(this);
                var old=Set(slot,option);float gain=Evidence.Score(this)-before;Set(slot,old);
                return gain;
            }
            internal Piece Set(int at,Piece p){
                var old=pieces[at];
                if(old!=null){count[old.a]--;count[old.b]--;}
                if(p!=null){count[p.a]++;count[p.b]++;}
                pieces[at]=p;
                return old;
            }
            internal float Gain(Piece p,out int replace,int exclude=-1){
                replace=-1;float best=float.NegativeInfinity;
                bool hasVacant=Array.IndexOf(pieces,null)>=0;
                float basis=Score();
                for(int j=0;j<9;j++){
                    if(j==exclude||hasVacant&&pieces[j]!=null)continue;
                    Piece old=Set(j,p);
                    float dif=Score()-basis;
                    if(dif>best){best=dif;replace=j;}
                    Set(j,old);if(hasVacant)break;
                }
                return best;
            }
            // Eligibility is a property of the game interface. Empty slots,
            // special non-selectable categories and duplicate choices are not actions.
            internal bool Selectable(int k,int prior,ISet<string> locked,int added){
                return k>0&&k<count.Length&&k!=prior&&k!=added&&k!=23&&k!=29&&k!=34&&k!=35&&count[k]>0&&!locked.Contains(names[k]);
            }
            internal float TwoGlyphs(string originalA,string originalB,ISet<string> locked,out string first,out string second,out float startGain){
                int old=Idx(originalA);float original=Score(),max=0;
                first=second="";startGain=0;
                if(old!=0)count[old]--;
                for(int k=1;k<count.Length;k++){
                    if(!Selectable(k,old,locked,0))continue;
                    count[k]++;
                    float d=Score()-original;
                    if(d>=12){
                        float extra;string other=BestGlyph(originalB,locked,out extra,k);
                        if(other!=""&&extra>=12&&(d+extra>max+.001f||Math.Abs(d+extra-max)<=.001f&&d>startGain)){
                            max=d+extra;first=names[k];second=other;startGain=d;
                        }
                    }
                    count[k]--;
                }
                if(old!=0)count[old]++;
                return max;
            }
            internal string BestGlyph(string existing,ISet<string> locked,out float gain,int added=0){
                int prior=Idx(existing);string best="";
                float cur=Score();gain=0;
                if(prior!=0)count[prior]--;
                for(int i=1;i<count.Length;i++){
                    if(!Selectable(i,prior,locked,added))continue;
                    count[i]++;
                    float d=Score()-cur;
                    count[i]--;
                    if(d>gain){gain=d;best=names[i];}
                }
                if(prior!=0)count[prior]++;
                return best;
            }
        }
        static Dictionary<int,Bid> offers=new Dictionary<int,Bid>();
        static int refreshed=-100;
        static int offerHash;
        static string lastTrade="";
        static int lastDecision;
        static int reserve;
        static void LogChoice(State s,string action,bool committed){
            if(String.IsNullOrEmpty(folder)||!committed&&action==lastTrade&&s.frame-lastDecision<240)return;
            if(!committed&&t-lastDecision<20)return;
            lastTrade=action;lastDecision=t;
            var ev=new Deliberation{frame=t,room=s.room,map=s.map,wins=s.wins,shield=s.shield,hp=s.hp,maxHp=s.maxHp,skull=s.skull,backup=s.nextSkull,items=s.items,slots=s.slots,gold=s.gold,quartz=s.darkQuartz,hearts=s.quartz,upgrades=s.upgrades,bones=s.bones,foodReserve=reserve,chosen=(committed?"act ":"plan ")+action,bids=offers.Values.OrderByDescending(q=>q.value-q.travel).Take(18).ToArray()};
            string line=JsonUtility.ToJson(ev);
            string rows=String.Join(",",Array.ConvertAll(ev.bids,x=>JsonUtility.ToJson(x)));
            File.AppendAllText(Path.Combine(folder,"decisions.jsonl"),line.Substring(0,line.Length-1)+",\"bids\":["+rows+"]}\n");
        }
    }
}
