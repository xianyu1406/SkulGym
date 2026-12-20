using System;
using System.Linq;
using System.Collections.Generic;
using System.Reflection;
using GameResources;
using HarmonyLib;
using Level.Dlc;
using Gear=Characters.Gear.Gear;
using Item=Characters.Gear.Items.Item;
using Weapon=Characters.Gear.Weapons.Weapon;
namespace SkulGym {
    public sealed partial class State {public string[] availablePacks;public string[] altars;}
    // Read the public ownership state. An item may enter the permanent set only
    // through the ordinary interaction and the game's own unlock notification.
    internal static class Expansion {
        internal static readonly bool requested=Environment.GetEnvironmentVariable("PILOT_MYTH")=="owned";
        static string[] accessible=new string[0];
        static readonly FieldInfo head=AccessTools.Field(typeof(MythologyAlter),"_headPrefab");
        static readonly FieldInfo items=AccessTools.Field(typeof(MythologyAlter),"_gears");
        public static void Observe(State s,InteractiveObject[] active){
            if(!requested)return;
            if(s.frame==0){
                var all=new List<GearReference>();
                var db=GearResource.instance;
                all.AddRange(db.weapons);all.AddRange(db.items);all.AddRange(db.essences);
                accessible=all.Where(r=>r!=null&&r.needUnlock&&r.obtainable&&(int)r.dlcTitle>=0&&r.dlcPurchased)
                   .Select(r=>r.type+"|"+r.name).Distinct().OrderBy(k=>k,StringComparer.Ordinal).ToArray();
            }
            s.availablePacks=accessible;
            if(accessible.Length==0)return;
            for(int i=0;i<active.Length;i++){
                var altar=active[i]as MythologyAlter;
                if(altar==null||!altar.activated)continue;
                var w=head.GetValue(altar)as Weapon;var pack=items.GetValue(altar)as Gear[];
                if(w==null||pack==null||pack.Length==0)continue;
                string gear=w.type+"|"+w.name+"|||"+w.rarity;
                var names=new List<string>();names.Add(gear);
                foreach(var g in pack){
                    if(g==null)continue;
                    var piece=g as Item;
                    names.Add(g.type+"|"+g.name+"|"+(piece!=null?piece.keyword1.ToString():"")+"|"+(piece!=null?piece.keyword2.ToString():"")+"|"+g.rarity);
                }
                if(s.altars==null)s.altars=new string[active.Length];
                s.altars[i]=String.Join("\t",names.ToArray());
            }
        }
    }
    internal static partial class Pilot {
        static int mythStart=-1,mythStage,mythLast=-800,mythItem,mythVisits;
        static string mythHead="";
        static readonly HashSet<string> noAltars=new HashSet<string>((Environment.GetEnvironmentVariable("PILOT_AVOID_ALTARS")??"").Split(','),StringComparer.OrdinalIgnoreCase);
        static int station=-1,closeFrames;
        static readonly HashSet<int> absent=new HashSet<int>();
        static readonly HashSet<int> observedPrompts=new HashSet<int>();
        static float MythBenefit(State s,Kit kit,string[] row,out bool exchange){
            var a=row[0].Split('|');exchange=false;
            if(a.Length<5||a[0]!="Weapon"||noAltars.Contains(a[1]))return -9999;
            string now=s.skill1+" "+s.skill2;
            float current=Pair(s,s.skull,s.rank,now,s.nextSkull,s.otherRank,s.otherSkills);
            float direct=Pair(s,a[1],a[4],"",s.nextSkull,s.otherRank,s.otherSkills);
            float other=Pair(s,s.skull,s.rank,now,a[1],a[4],"");
            exchange=other>direct && !String.IsNullOrEmpty(s.nextSkull);
            float utility=(String.IsNullOrEmpty(s.nextSkull)?other:Math.Max(direct,other))-current;
            double delta=0;int count=0,valid=0;
            foreach(var gear in row){
                var fields=gear.Split('|');
                if(fields.Length!=5||blockedUnlocks.Contains(fields[1])||blockedUnlocks.Contains("*"))return -9999;
                string key=fields[0]+"|"+fields[1];
                if(Array.IndexOf(s.availablePacks,key)<0)return -9999;
                if(Array.IndexOf(s.unlocked,key)>=0)continue;
                count++;
                if(fields[0]=="Item"){
                    PoolVerdict value;
                    if(!decisions.TryGetValue(gear,out value))decisions[gear]=value=AssessPool(fields);
                    if(value.contexts>=12){valid++;delta+=Math.Max(-10,Math.Min(12,value.lower));}
                }
            }
            if(count==0)return -9999;
            if(acquisitionPlan.fromState){
                foreach(var gear in row){
                    var data=gear.Split('|');string k=data[0]+"|"+data[1];
                    if(Array.IndexOf(s.unlocked,k)<0&&Array.IndexOf(acquisitionPlan.required,k)<0)return -9999;
                }
            }
            // Value the combined pool and require a useful or non-sacrificing
            // trade for the run in progress. A future fresh start may fit better.
            // Visiting a previously unseen licensed altar is voluntary. Once the
            // player has entered, evaluate the least costly available combination.
            // The displaced head is offered on the ground by the ordinary game.
            if(utility<0&&!String.IsNullOrEmpty(s.nextSkull))utility*=1.65f;
            return utility+count*5+(float)delta-2*Math.Max(0,count-valid-1);
        }
        static int MythMove(State s,int i,string why){
            float dx=X(s,i)-s.footX,dy=Y(s,i)-s.footY;
            if(Popup(s,i)){
                if(t-mythLast<60)return 0;
                int use=DoUse();
                if(use!=0){LogChoice(s,why,true);mythLast=t;mythVisits++;}
                Why=why;
                return use;
            }
            int step=nav.Go(s,X(s,i),Y(s,i),true);Why=why+" "+nav.note;
            if(Math.Abs(dx)<.22f&&Math.Abs(dy)<.9f&&s.grounded)return t%45<22?R:L;
            return step;
        }
        static int Mythology(State s){
            if(t<3||mythStart>t){mythStage=0;mythStart=-1;mythLast=-600;mythVisits=0;mythHead="";absent.Clear();observedPrompts.Clear();station=-1;closeFrames=0;}
            if(!Expansion.requested||acquisitionPlan==null||!Accumulating() || s.availablePacks==null||s.availablePacks.Length==0 ||
                Chapter(s)!=1||s.combat||s.dialogue||s.blocked||s.enemyCount>0||s.unlocked==null)return -1;
            if(mythStage==4||mythStart>=0&&t-mythStart>8200||mythVisits>=9)return -1;
            int gate=-1,exit=-1,drop=-1,candidate=-1;float best=-500;
            bool exchange=false;
            for(int i=0;i<s.objectCount;i++){
                if(Usable(s,i)==0||s.prices[i]!=0)continue;
                string n=s.objectNames[i];
                if(n.EndsWith("/DLC Entry"))gate=i;
                if(n.StartsWith("MythologyAlter/")&&Popup(s,i))observedPrompts.Add(s.objectIds[i]);
                if((n.EndsWith("/Normal Gate")||n.EndsWith("/Hard Gate"))&&mythStart>=0)exit=i;
                if(n.IndexOf("DLC Exit",StringComparison.OrdinalIgnoreCase)>=0)exit=i;
                if(n.StartsWith("DroppedGear/")&&mythHead!=""&&(s.stock[i]??"").StartsWith("Weapon|"+mythHead+"|"))drop=i;
            }
            if(mythStage==0 && gate>=0){
                if(!s.availablePacks.Any(key=>Array.IndexOf(s.unlocked,key)<0))return -1;
                if(blockedUnlocks.Contains("*")||!s.availablePacks.Any(q=>q.StartsWith("Weapon|")&&Array.IndexOf(s.unlocked,q)<0&&!noAltars.Contains(q.Split('|')[1])))return -1;
                if(acquisitionPlan.fromState){
                    if(!s.availablePacks.Any(k=>Array.IndexOf(s.unlocked,k)<0&&Array.IndexOf(acquisitionPlan.required,k)>=0))return -1;
                }else if(!String.IsNullOrEmpty(s.nextSkull) && s.nextSkull!="Skul" && s.skull!="Skul" && s.difficulty>=1 && acquisitionPlan.rounds==0)return -1;
                if(mythStart<0){mythStart=t;offers.Clear();}
                int mv=MythMove(s,gate,"visit expansion");
                if((mv&Use)!=0)mythStage=1;
                return mv;
            }
            if(mythStart<0)return -1;
            if(t-mythLast<65){Why="observe altar";return 0;}
            if(mythHead!=""&&Array.IndexOf(s.unlocked,"Weapon|"+mythHead)>=0)mythStage=3;
            if(drop>=0 && mythStage==2){
                if(mythItem!=0&&!String.IsNullOrEmpty(s.nextSkull)&&s.swapReady){
                    mythItem=0;mythLast=t-35;Why="preserve main head";return Swap;
                }
                return MythMove(s,drop,"receive legendary head "+mythHead);
            }
            if(mythStage==1 && s.altars!=null){
                string key="";var kit=new Kit(s);Roster(s.unlocked);offers.Clear();
                for(int i=0;i<s.objectCount;i++){
                    if(Usable(s,i)==0||s.prices[i]!=0||String.IsNullOrEmpty(s.altars[i]))continue;
                    if(absent.Contains(s.objectIds[i]))continue;
                    bool flip;var row=s.altars[i].Split('\t');
                    float v=MythBenefit(s,kit,row,out flip);
                    var identity=row[0].Split('|')[1];int id=s.objectIds[i];
                    offers[id]=new Bid{id=id,index=i,kind="MythologyAlter",action="evaluate altar "+identity,
                        offer=s.altars[i],price=0,value=v,marginal=v,reason=v<-500?"avoid bundle":"compare complete bundle",extra="available through owned expansion"};
                    if(observedPrompts.Contains(id)&&v>-500)v+=2.5f;
                    if(v>best){best=v;candidate=i;key=identity;exchange=flip;}
                }
                if(candidate>=0){
                    if(station!=s.objectIds[candidate]){station=s.objectIds[candidate];closeFrames=0;}
                    float around=X(s,candidate)-s.footX;
                    if(Math.Abs(around)<.78f&&!Popup(s,candidate)&&s.grounded){
                        if(++closeFrames>85){
                            absent.Add(station);nav.Forget();Why="reconsider unavailable offer";return 0;
                        }
                        if(closeFrames>21){Why="verify altar range";return closeFrames<38?R:closeFrames<69?L:R;}
                    }
                    int mv=MythMove(s,candidate,"select altar "+key);
                    if((mv&Use)!=0){mythStage=2;mythHead=key;mythItem=exchange?1:0;}
                    return mv;
                }
                if(t-mythLast>300)mythStage=3;
            }
            if(mythStage==2&&t-mythLast>620){
                absent.Add(station);mythStage=1;mythHead="";nav.Forget();mythLast=t;
            }
            if(mythStage==3){
                if(exit>=0){
                    int mv=MythMove(s,exit,"return from altar");if((mv&Use)!=0)mythStage=4;return mv;
                }
                if(gate>=0){mythStage=4;return -1;}
            }
            if(t-mythLast>690)return -1;
            Why="watch expansion";return 0;
        }
    }
}
