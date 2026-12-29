using System;
using System.IO;
using System.Globalization;
using Timer=System.Diagnostics.Stopwatch;

namespace SkulGym {
    internal sealed partial class Walk {
        // Private evidence only. This observer never supplies an action.
        internal static class ActionOutcome {
            static StreamWriter trace,impacts,uses,scores;
            static long zero;
            static int last,room,actor,applied,ranked,original,first,position;
            static int offers,approved,fired,count;
            static double credited;
            static string F(float x){return x.ToString("R",CultureInfo.InvariantCulture);}
            static string D(double x){return x.ToString("R",CultureInfo.InvariantCulture);}
            static string Clean(string s){return (s??"").Replace('\t',' ').Replace('\r',' ').Replace('\n',' ');}
            static StreamWriter Writer(string dir,string file){
                return new StreamWriter(new FileStream(Path.Combine(dir,file),FileMode.CreateNew,
                    FileAccess.Write,FileShare.Read,65536),new System.Text.UTF8Encoding(false),65536);
            }
            internal static void Start(string dir){
                string mode=Environment.GetEnvironmentVariable("GYM_OUTCOME_STUDY");
                if(String.IsNullOrEmpty(mode))return;
                if(mode!="observe"||trace!=null||!ActionStudy.Active||LiftStudy.Apply)
                    throw new InvalidOperationException("Observer is restricted to private study mode");
                zero=Timer.GetTimestamp();last=-1;room=actor=applied=0;
                ranked=first=-1;position=original=0;count=offers=approved=fired=0;credited=0;
                trace=Writer(dir,"outcomes.tsv");
                impacts=Writer(dir,"impacts.tsv");
                uses=Writer(dir,"use-requests.tsv");
                scores=Writer(dir,"focus-scores.tsv");
                trace.WriteLine("tick\tat\troom\tversion\theld\tsampled\tmask\tvalid\tground\tfought\tactor\tchoice\toriginal\tchoices\ttotal\thitCount\tdealt\ttaken\tkills\tgold\tbones\thp\tshield\tquartz\tcleared\tblocked\tdialogue\tfocus\trequested\tallowed\tprior\twait\tkeep\tobjects\titems\tname\tmode\toffer\tprice\treason\tsum\trequestTick\thz");
                impacts.WriteLine("seq\tat\ttick\troom\tactor\tkey\tvictim\tamount\tcredited\tsum");
                uses.WriteLine("tick\tat\tlast\tprevious\tclock\tformer\tdelta\tlogic\twall\tfire");
                scores.WriteLine("tick\troom\tactor\tlast\tvalue\tgapX\tgapY\tfrom\tto\tpx\tpy\tx\ty\thp\thidden");
            }
            internal static void End(){
                if(trace==null)return;
                trace.Dispose();impacts.Dispose();uses.Dispose();scores.Dispose();
                trace=null;impacts=null;uses=null;scores=null;
            }
            internal static void Credit(int victim,double magnitude,double total){
                if(trace==null)return;
                credited+=magnitude;
                impacts.WriteLine(String.Join("\t",++count,Timer.GetTimestamp()-zero,last,room,actor,applied,victim,D(magnitude),D(credited),D(total)));
            }
            internal static int PreviousTick {get{return last;}}
            internal static bool Enabled {get{return trace!=null;}}
            internal static void Requested(int t,int priorUse,int previous,float now,float former){
                if(trace==null)return;
                bool logic=t-priorUse<15||(previous&2048)!=0;
                bool wall=now-former<.209f;
                bool allow=!logic&&!wall;
                if(offers==0)first=t;
                offers++;if(allow)approved++;
                uses.WriteLine(String.Join("\t",t,Timer.GetTimestamp()-zero,priorUse,previous,F(now),F(former),
                   F(now-former),logic?1:0,wall?1:0,allow?1:0));
            }
            internal static void Candidate(State s,int i,int prior,float value,float dx,float dy,
                                           Floor a,Floor b,float x,float y,float hp){
                if(trace==null)return;
                if(ranked!=s.frame){ranked=s.frame;original=prior;position=0;fired=0;}
                int id=s.enemyIds[i];
                scores.WriteLine(String.Join("\t",s.frame,s.room,id,prior,F(value),F(dx),F(dy),
                    a==null?-1:a.id,b==null?-1:b.id,F(s.footX),F(s.footY),F(x),F(y),F(hp),s.enemies[13*i+12]!=0?1:0));
                position++;
            }
            internal static void Selected(State s,int index){
                if(trace==null||index<0)return;
                fired=s.enemyIds[index];
            }
            static string Text(string[] a,int k){
                return a==null||k<0||k>=a.Length?"":Clean(a[k]);
            }
            internal static void Frame(Walk w,State s,int key,int prior,int wait,int keep,string why,double sum){
                if(trace==null)return;
                bool fight=ActionStudy.Fought(s.frame);
                int i=s.interacting!=0&&s.objectIds!=null?Array.IndexOf(s.objectIds,s.interacting):-1;
                int price=i>=0&&s.prices!=null&&i<s.prices.Length?s.prices[i]:-1;
                last=s.frame;room=s.room;actor=ActionStudy.Actor(last);applied=key;
                bool eligible=ranked==s.frame,ready=s.hasCollider&&!s.blocked&&!s.dialogue;
                trace.WriteLine(String.Join("\t",last,Timer.GetTimestamp()-zero,room,w.version,s.held,s.sampled,key,ready?1:0,
                    s.grounded?1:0,fight?1:0,actor,eligible?fired:0,eligible?original:0,eligible?position:0,D(credited),count,
                    F(s.damage),F(s.taken),s.kills,s.gold,s.bones,F(s.hp),F(s.shield),s.darkQuartz,s.cleared?1:0,
                    s.blocked?1:0,s.dialogue?1:0,s.interacting,offers,approved,prior,wait,keep,s.objectCount,s.items==null?-1:s.items.Length,
                    Text(s.objectNames,i),Text(s.interactionModes,i),Text(s.stock,i),price,Clean(why),D(sum),first,Timer.Frequency));
                offers=approved=0;first=-1;
            }
        }
    }
}
