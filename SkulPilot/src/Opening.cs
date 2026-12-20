using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using UnityEngine;
namespace SkulGym {
#pragma warning disable 0649
    [Serializable] internal class RouteEstimate {
        public string[] teams;
        public float[] adjust,support;
    }
    [Serializable] internal class TeamForecast {
        public string[] teams;public float[] early,late,support;
    }
    [Serializable] internal class OpeningEvidence {
        public int version;public string[] teams;public float[] bias,uncertainty;public float unseen;
        static string Canon(string s){
            if(String.IsNullOrEmpty(s))return "";
            if(s.Length>=2 && s[s.Length-2]=='_' && Char.IsDigit(s[s.Length-1]))s=s.Substring(0,s.Length-2);
            return s.ToLowerInvariant();
        }
        internal static OpeningEvidence current;
        internal static TeamForecast team;
        static RouteEstimate route;
        internal static float Route(string a,string b,int difficulty){
            if(route==null || difficulty<0)return 0;
            string x=Canon(a),y=Canon(b);
            int i=Array.IndexOf(route.teams,String.CompareOrdinal(x,y)<0?x+"|"+y:y+"|"+x);
            if(i<0)return 0;
            return route.adjust[i]*Math.Min(1,route.support[i]/3)*(.10f+.09f*difficulty);
        }
        internal static float Team(string a,string b,float future,out float support){
            support=0;
            if(team==null || String.IsNullOrEmpty(a)||String.IsNullOrEmpty(b))return 0;
            string x=Canon(a),y=Canon(b);
            int n=Array.IndexOf(team.teams,String.CompareOrdinal(x,y)<0?x+"|"+y:y+"|"+x);
            if(n<0)return 0;
            support=team.support[n];
            return (1-future)*team.early[n]+future*team.late[n];
        }
        internal static void Load(){
            var path=Environment.GetEnvironmentVariable("PILOT_OPENING");
            current=null;team=null;route=null;
            if(!String.IsNullOrEmpty(path)){
                current=JsonUtility.FromJson<OpeningEvidence>(File.ReadAllText(path));
                string longView=Path.Combine(Path.GetDirectoryName(path),"route.json");
                if(File.Exists(longView)){
                    route=JsonUtility.FromJson<RouteEstimate>(File.ReadAllText(longView));
                    if(route.teams.Length!=route.adjust.Length || route.teams.Length!=route.support.Length)
                        throw new InvalidDataException("Route score shape");
                }
                string learned=Path.Combine(Path.GetDirectoryName(path),"teamwork.json");
                if(File.Exists(learned)){
                    team=JsonUtility.FromJson<TeamForecast>(File.ReadAllText(learned));
                    if(team.early.Length!=team.teams.Length||team.late.Length!=team.teams.Length||team.support.Length!=team.teams.Length)
                        throw new InvalidDataException("Team prior shape");
                }
                if((current.version!=1&&current.version!=2)||current.teams.Length!=current.bias.Length||current.version==2&&(current.uncertainty==null||current.uncertainty.Length!=current.bias.Length))throw new InvalidDataException("Opening prior shape");
            }
        }
        internal static float BudgetRisk(string a,string b){
            if(current==null||current.version<2)return 0;
            string x=Canon(a),y=Canon(b);
            int n=Array.IndexOf(current.teams,String.CompareOrdinal(x,y)<0?x+"|"+y:y+"|"+x);
            return .22f*(n<0?current.unseen:current.uncertainty[n]);
        }
        internal static float Conservative(string a,string b){return Adjustment(a,b)-BudgetRisk(a,b);}
        internal static float Adjustment(string a,string b){
            if(current==null)return 0;
            string x=Canon(a),y=Canon(b);
            var key=String.CompareOrdinal(x,y)<0?x+"|"+y:y+"|"+x;
            int n=Array.IndexOf(current.teams,key);
            return n>=0?current.bias[n]:0;
        }
    }
#pragma warning restore 0649
    internal static partial class Pilot {
        class Rotation {
            internal List<string> seen=new List<string>();
            internal int presses;
            internal bool complete;
            internal string first="",next="";
            public bool Update(string item){
                if(complete)return true;
                if(!seen.Contains(item)){seen.Add(item);return false;}
                complete=(seen.Count>=3 && seen[0]==item && presses>=seen.Count) || presses>=40;
                return complete;
            }
        }
        static Rotation skullWheel,itemWheel;
        static string GradeAtStart(string name){
            return Any(name,"Skeleton Thief Werewolf Recruit Wizard EntSkul")?"Common":"Rare";
        }
        static bool BuySecond(State s,bool skull){
            int price=10;
            if(skull&&Array.IndexOf(s.tech,"SuppliesManufacturingMachine")>=0)price+=10;
            return s.darkQuartz>=price;
        }
        static void PlanHeads(State s,Rotation wheel){
            offers.Clear();int seq=0;
            HashSet<string> computed=new HashSet<string>();
            bool canPair=BuySecond(s,true)&&wheel.seen.Count>1;
            string requested=style=="auto"||style=="magic"?"":Starter(s);
            if(!wheel.seen.Contains(requested))requested="";
            float best=float.MinValue;
            foreach(string a in wheel.seen){
                if(requested!=""&&a!=requested)continue;
                foreach(string b in canPair?wheel.seen:new List<string>{"Skul"}){
                    if(a==b)continue;
                    string key=String.CompareOrdinal(a,b)<0?a+"|"+b:b+"|"+a;
                    if(!computed.Add(key))continue;
                    float baseline=Pair(s,a,GradeAtStart(a),"",b,GradeAtStart(b),"");
                    float prior=OpeningEvidence.Adjustment(a,b);
                    float affinity=(Magic(a)+Magic(b)-1)*(s.traits[0]-s.traits[4])*.7f;
                    if(Has(key,"Shield"))affinity+=s.traits[6]*2.2f;
                    if(Has(key,"Ghoul") && canPair && style=="auto" && s.bones==0)affinity-=2f;
                    if(Has(key,"Ghoul")&&s.clearedLevel<7)affinity-=5;
                    if(style=="survive"||style=="alchemy")affinity+=Has(key,"Shield")?25:0;
                    if(style=="ice"&&Has(key,"Ghoul"))affinity+=10;
                    float observed;
                    float future=OpeningEvidence.Team(a,b,.40f,out observed);
                    float risk=style=="auto"||style=="magic"?OpeningEvidence.BudgetRisk(a,b)*(1-observed*.32f):0;
                    if(style=="magic")affinity+=24*(Magic(a)+Magic(b)-1);
                    float plan=s.difficulty<0?0:future*.72f*Math.Min(1,.4f+.06f*s.difficulty);
                    float distant=style=="auto"?OpeningEvidence.Route(a,b,s.difficulty):0;
                    float score=baseline*.34f+prior+affinity-risk+plan+distant;
                    string x=a,y=b;
                    if(requested=="" && canPair && Has(x,"Shield")){x=b;y=a;}
                    var q=new Bid{kind="starter",id=++seq,action="pair "+x+" + "+y,price=canPair?10:0,currency="DarkQuartz",offer=key,
                        value=score,reason="opening estimate",extra="kit "+baseline.ToString("F1")+" / observed "+prior.ToString("F1")+" / traits "+affinity.ToString("F1")+" / uncertainty "+risk.ToString("F1")+" / later team "+plan.ToString("F1")+" / whole run "+distant.ToString("F1")};
                    offers[q.id]=q;
                    if(score>best){best=score;wheel.first=x;wheel.next=y;}
                }
            }
            if(String.IsNullOrEmpty(wheel.first)){wheel.first=wheel.seen[0];wheel.next="";}
            LogChoice(s,"pair "+wheel.first+" + "+(wheel.next==""?"Skul":wheel.next),false);
        }
        static string MatchItem(string icon){
            if(icon=="DimLightDarkcite")return "DimLightDarkQuartz";
            if(Has(icon,"RecoveryRoot")||Has(icon,"Carrot"))return "RecoveryRoot";
            return icon.Replace("Caerleon","Carleon");
        }
        static void PlanSupplies(State s,Rotation wheel){
            offers.Clear();int seq=0;var inventory=new Dictionary<string,string>();
            if(reference!=null)foreach(string r in reference.offers){
                var line=r.Split('\t')[1];inventory[line.Split('|')[0]]=line;
            }
            inventory["RecoveryRoot"]="RecoveryRoot|Revenge|Mutation|Common";
            inventory["HatredStone"]="HatredStone|Artifact|Revenge|Common";
            inventory["DimLightDarkQuartz"]="DimLightDarkQuartz|Antique|Revenge|Common";
            var kit=new Kit(s);float best=float.MinValue;bool pair=BuySecond(s,false);
            for(int i=0;i<wheel.seen.Count;i++){
                var a=wheel.seen[i];string ra;
                if(!inventory.TryGetValue(MatchItem(a),out ra))continue;
                var first=new Piece(ra.Split('|'),0,kit.m,s);kit.Set(0,first);float firstSolo=kit.Score();
                for(int j=pair?i+1:-1;j<(pair?wheel.seen.Count:0);j++){
                    var b=j<0?"":wheel.seen[j];string rb;float secondSolo=0;
                    if(j>=0){
                        if(!inventory.TryGetValue(MatchItem(b),out rb))continue;
                        var second=new Piece(rb.Split('|'),0,kit.m,s);
                        kit.Set(0,second);secondSolo=kit.Score();kit.Set(0,first);kit.Set(1,second);
                    }
                    float score=kit.Score();
                    string u=firstSolo>=secondSolo?a:b,v=firstSolo>=secondSolo?b:a;
                    if(j>=0&&MatchItem(v)=="DimLightDarkQuartz"){var tmp=u;u=v;v=tmp;}
                    var q=new Bid{kind="starter",id=++seq,action="start "+u+(v!=""?" + "+v:""),price=pair?10:0,currency="DarkQuartz",offer=u+"|"+v,value=score,reason="combined item value",extra=""};
                    offers[q.id]=q;
                    if(score>best){best=score;wheel.first=u;wheel.next=v;}
                    kit.Set(1,null);
                }
                kit.Set(0,null);
            }
            if(wheel.first=="")wheel.first=wheel.seen[0];
            LogChoice(s,"start "+wheel.first+" + "+wheel.next,false);
        }
        static string VisibleChoice(State s,bool skull,string icon){
            var rot=skull?skullWheel:itemWheel;
            if(t-castleLast>=17 && rot.Update(icon) && rot.first==""){
                if(skull)PlanHeads(s,rot);else PlanSupplies(s,rot);
                // Only the strongest alternatives are retained in the public decision log.
                offers.Clear();
            }
            if(!rot.complete)return "";
            return (skull?castleSelected:s.items.Length)>0?rot.next:rot.first;
        }
    }
}
