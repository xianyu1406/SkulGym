using System;
using System.Collections.Generic;
using System.Linq;
namespace SkulGym {
    internal static partial class Pilot {
        static CompanionQuote AssessCompanion(State s,string name,string grade,float mix){
            if(String.IsNullOrEmpty(name))return new CompanionQuote();
            bool preferred=Any(name,"Golem Ifrit Orc Slime EvilEye Medusa Cyclops Archdemon Succubus ShadowKnights");
            float raw=CompanionQuote.Base(Grade(grade),preferred);
            return new CompanionQuote(raw,ExchangePrice(s,name,mix,raw),Evidence.Companion(name));
        }
        static float CompareCompanion(State s,string name,string grade,float mix,Bid bid,out bool usable){
            var candidate=AssessCompanion(s,name,grade,mix);
            var equipped=AssessCompanion(s,s.hasEssence?s.essence:null,s.essenceRank,mix);
            usable=candidate.usable>0;
            bid.empirical=candidate.prior-equipped.prior;
            bid.extra=String.Format(System.Globalization.CultureInfo.InvariantCulture,
              "companion candidate={0:F3} incumbent={1:F3} adjusted={2:F3}",
              candidate.Total,equipped.Total,candidate.usable-candidate.raw);
            return CompanionQuote.Delta(candidate,equipped);
        }
        static string inscriptionTarget="";
        static int glyphId,startGlyph,lastGlyph;
        static readonly HashSet<int> fixedGlyphs=new HashSet<int>();

        sealed class PendingTrade {
            public int room,tick,amount,price,slot,visits;
            public string owned,acquired;
        }
        static PendingTrade requestedBack;
        static void RecordReturn(State s,Bid bid){
            if(bid==null||!Accumulating()||bid.price<=0||bid.replace<0||!bid.action.StartsWith("unlock ")||
               !bid.offer.StartsWith("Item|")||bid.marginal>=0)return;
            var existing=s.slots[bid.replace];
            if(String.IsNullOrEmpty(existing))return;
            string id=existing.Split('|')[0];
            requestedBack=new PendingTrade{room=s.room,tick=s.frame,slot=bid.replace,price=bid.price,amount=s.darkQuartz,
                owned=existing,acquired=bid.offer.Split('|')[1],visits=s.slots.Count(x=>x==existing)};
        }
        static void RestoreSet(State s,Kit kit){
            var a=requestedBack;
            if(a==null||!Accumulating())return;
            if(a.room!=s.room||a.tick>s.frame||s.frame-a.tick>950){requestedBack=null;return;}
            if(s.darkQuartz>a.amount-a.price||Array.IndexOf(s.unlocked,"Item|"+a.acquired)<0)return;
            if(s.slots.Count(x=>x==a.owned)>=a.visits){requestedBack=null;return;}
            for(int i=0;i<s.objectCount;i++){
                if(Usable(s,i)==0||s.prices[i]!=0||s.stock[i]!="Item|"+a.owned)continue;
                var id=s.objectIds[i];var piece=new Piece(s.stock[i].Split('|'),1,kit.m,s);
                int any;float best=kit.Gain(piece,out any);
                if(best<-.01f){requestedBack=null;return;}
                int back=Array.FindIndex(s.slots,x=>x!=null&&x.StartsWith(a.acquired+"|"));
                if(back<0)back=any;
                if(back<0||s.items.Length<9)back=-1;
                // Re-evaluate the exact return against any new synergies.
                if(back>=0){
                    var old=kit.Set(back,piece);float gain=kit.Score()-kit.baseScore;kit.Set(back,old);
                    if(gain<-.005f){back=any;if(best<1){requestedBack=null;return;}}
                }
                offers[id]=new Bid{id=id,index=i,kind="DroppedGear",offer=s.stock[i],action="Item "+piece.name,
                   replace=back,price=0,currency="Gold",reason="restore after unlock",value=800,marginal=best,
                   extra="recovered drop after "+a.acquired};
                skip.Remove(id);return;
            }
        }
        static bool CollectionChoice(State s,Kit kit,Bid offer,string[] data){
            PoolVerdict v;
            if(!decisions.TryGetValue(offer.offer,out v))decisions[offer.offer]=v=AssessPool(data);
            if(data[0]=="Item"){
                int slot;var option=new Piece(data,1,kit.m,s);
                offer.marginal=kit.Gain(option,out slot);offer.empirical=kit.EvidenceDelta(option,slot);
                if(kit.len>=9)offer.replace=slot;
            }else if(data[0]=="Quintessence"){
                bool usableCompanion;offer.marginal=CompareCompanion(s,data[1],data[4],kit.m,offer,out usableCompanion);
            }else if(data[0]=="Weapon"){
                string current=s.skill1+" "+s.skill2;
                float now=Pair(s,s.skull,s.rank,current,s.nextSkull,s.otherRank,s.otherSkills);
                float replace=Pair(s,data[1],data[4],"",s.nextSkull,s.otherRank,s.otherSkills);
                float second=Pair(s,s.skull,s.rank,current,data[1],data[4],"");
                offer.switchFirst=second>replace&&!String.IsNullOrEmpty(s.nextSkull);
                offer.marginal=(String.IsNullOrEmpty(s.nextSkull)?second:Math.Max(replace,second))-now;
            }else {offer.reason="unknown permanent offer";return false;}
            bool sacrifice=(data[0]=="Item"?kit.len>=9:data[0]=="Weapon"?!String.IsNullOrEmpty(s.nextSkull):s.hasEssence);
            bool reversible=false;
            if(sacrifice && offer.marginal<0){
                // A reshuffle is eligible only in a safe shop, for purchases meant for
                // the collection. No assumptions about the return of a weapon or essence.
                if(data[0]=="Item" && offer.replace>=0 && !s.combat && Has(s.map,"BlackMarket") && s.hp>.44f*s.maxHp){
                    float expected=0.82000f*(.6f+.4f*Math.Min(1,s.hp/Math.Max(1,s.maxHp)));
                    float paidRisk=-offer.marginal*(1-expected);
                    reversible=acquisitionPlan.fromState||paidRisk<5.5f+Math.Min(16,acquisitionPlan.rounds*.46f);
                }
                if(!reversible&&!acquisitionPlan.fromState){offer.reason="keep run intact";return false;}
            }
            int past=Array.IndexOf(acquisitionPlan.names,data[0]+"|"+data[1]);
            int n=past<0?0:acquisitionPlan.visits[past];
            string why;
            float value;
            var rule=acquisitionPlan;
            if(rule.fromState){
                int left=rule.required.Count(x=>Array.IndexOf(s.unlocked,x)<0);
                value=CollectionValue.Rank(offer.marginal,(float)v.lower,(float)v.advantage,(float)v.coverage,v.contexts>=12,
                    offer.price,s.darkQuartz,rule.reserve,left,rule.eligible,rule.policy=="targets",rule.collectionOnly,
                    rule.preference,s.hp/Math.Max(1,s.maxHp),reversible,out why);
            }else value=Priority(reversible?offer.marginal*.28f:offer.marginal,(float)v.lower,(float)v.advantage,(float)v.coverage,offer.price,s.darkQuartz,acquisitionPlan.reserve,
                                acquisitionPlan.rounds,n,acquisitionPlan.remaining,acquisitionPlan.average,acquisitionPlan.policy=="targets",v.contexts>=12,out why);
            offer.extra=(v.rest??"")+" / "+why;
            if(value<=0){offer.reason="wait for better terms";return false;}
            offer.action="unlock "+data[1];offer.reason=reversible?"temporary exchange":"planned collection";
            offer.value=121+Math.Min(70,value);
            return true;
        }

        static void NewShelf(){
            offers.Clear();refreshed=-100;offerHash=0;lastTrade="";lastDecision=-100;
            reserve=0;glyphId=startGlyph=lastGlyph=0;fixedGlyphs.Clear();inscriptionTarget="";
        }
        // Already observed damage mix and current stat ratios measure the
        // investment that must be rebuilt when a head changes damage type.
        static float Conversion(State s,string a,string b){
            if(String.IsNullOrEmpty(a)||String.IsNullOrEmpty(b))return 0;
            float observed=s.physicalDealt+s.magicDealt;
            float credibility=observed/(5200+observed);
            float ratio=(float)Math.Log((.12f+Math.Max(.01f,s.magicScale))/(.12f+Math.Max(.01f,s.physicalScale)));
            float wanted=style=="magic"?.88f:.5f+(s.measuredMagic-.5f)*credibility;
            float alignment=.5f*(Magic(a)+Magic(b))-.5f;
            float preference=(wanted-.5f)*(style=="magic"?88:23);
            float carry=14*Math.Max(-1.5f,Math.Min(1.5f,ratio));
            return alignment*(preference+carry);
        }
        static void PriceChoices(State s){
            equipmentBook.Observe(s);
            int sig=s.gold*17+s.darkQuartz*153+s.items.Length*47+s.bones*121+s.objectCount;
            for(int i=0;i<s.objectCount;i++)if(Usable(s,i)>0)sig^=s.objectIds[i]*73;
            if(copyJob!=null){
                for(int j=0;j<s.slots.Length;j++)sig=unchecked(sig*31+(s.slots[j]??"").GetHashCode());
            }
            if(t-refreshed<24&&offerHash==sig)return;
            refreshed=t;offerHash=sig;offers.Clear();
            var kit=new Kit(s);Evolutions sequence=null;var fixedKeys=new HashSet<string>();
            reserve=0;int fee=0;
            for(int i=0;i<s.objectCount;i++){
                if(Usable(s,i)==0)continue;
                if(Has(s.objectNames[i],"AbilityBuffDisplay")&&s.hp<s.maxHp*(Chapter(s)>=5?.98f:.80f)){
                    fee=s.prices[i];reserve=fee<=s.gold?fee:0;
                }
                if(Has(s.stock[i],"Inscription|")){
                    var a=s.stock[i].Split('|');if(a.Length>=2&&a[1]!="")fixedKeys.Add(a[1]);
                }
            }
            var shopping=new Dictionary<int,Piece>();
            float proportion=s.hp/Math.Max(1,s.maxHp);
            int close=Chapter(s);
            for(int i=0;i<s.objectCount;i++){
                if(Usable(s,i)==0)continue;
                string nm=s.objectNames[i],kind=nm.Split('/')[0],stock=s.stock[i]??"",currency=s.currency[i]??"";
                int id=s.objectIds[i],cost=s.prices[i];
                var b=new Bid{id=id,index=i,kind=kind,action=kind,price=cost,offer=stock,currency=currency,value=-100,reason="no action",extra=""};
                bool quartz=currency=="DarkQuartz";
                if(FieldOffer(s,b,kit)){offers[id]=b;continue;}
                if(quartz&&kind=="DroppedGear"&&cost>0){
                    if(!AllowUnlock(s,stock.Split('|'),b)){offers[id]=b;continue;}
                    if(Accumulating()){CollectionChoice(s,kit,b,stock.Split('|'));offers[id]=b;continue;}
                    var data=stock.Split('|');
                    int slot;var candidate=new Piece(data,1,kit.m,s);
                    b.marginal=kit.Gain(candidate,out slot);b.empirical=kit.EvidenceDelta(candidate,slot);
                    if(kit.len>=9&&b.marginal<0){b.reason="keep run intact";offers[id]=b;continue;}
                    if(kit.len>=9)b.replace=slot;
                    b.action="unlock "+data[1];b.value=134+Math.Min(70,b.marginal);offers[id]=b;continue;
                }
                int balance=quartz?s.darkQuartz:s.gold;
                if(kind=="DroppedGear"&&stock.Length>0){
                    var data=stock.Split('|');if(data.Length<5)continue;
                    b.action=data[0]+" "+data[1];
                    if(cost>balance){b.reason="insufficient";offers[id]=b;continue;}
                    if(data[0]=="Item"){
                        var p=new Piece(data,1,kit.m,s);
                        int at;float value=kit.Gain(p,out at);
                        if(at>=0&&kit.pieces[at]!=null)b.replace=at;
                        b.marginal=value;b.empirical=kit.EvidenceDelta(p,at);
                        b.itemStat=p.stat;b.observedStats=ItemStats.Describe(s,p.name);
                        b.reason="equipment delta";
                        if(at>=0)b.extra=b.replace<0?"vacant":kit.pieces[at].name;
                        if(!quartz&&cost>0)shopping[id]=p;
                        if(value>0){
                            float spend=cost>0?(quartz?Math.Min(17,cost*.009f):cost*StockOutlook.GoldValue(s,s.gold-reserve)):0;
                            float threshold=(b.replace>=0?4:0)+spend;
                            if(cost>0&&balance-cost<reserve&&!quartz&&value<95)threshold+=110;
                            if(quartz&&cost>0 && balance-cost<20&&value<68)threshold+=45;
                            if(value>threshold)b.value=72+value-spend+(quartz&&cost>0?18:0);
                            else b.reason="save funds";
                        }else if(cost==0&&s.canSalvage[i]&&s.items.Length>=9){
                            b.value=43;b.discard=true;b.action="salvage "+data[1];b.reason="salvage inferior";
                        }
                    }else if(data[0]=="Weapon"){
                        string current=s.skill1+" "+s.skill2;
                        float strength=PairReliability(s);
                        float hold=Pair(s,s.skull,s.rank,current,s.nextSkull,s.otherRank,s.otherSkills)+strength*OpeningEvidence.Conservative(s.skull,s.nextSkull);
                        float take=Pair(s,data[1],data[4],"",s.nextSkull,s.otherRank,s.otherSkills);
                        if(String.IsNullOrEmpty(s.nextSkull))take=Pair(s,data[1],data[4],"",s.skull,s.rank,current);
                        float alt=Pair(s,s.skull,s.rank,current,data[1],data[4],"")+strength*OpeningEvidence.Conservative(s.skull,data[1]);
                        if(!String.IsNullOrEmpty(s.nextSkull))take+=strength*OpeningEvidence.Conservative(data[1],s.nextSkull);
                        // A free head still sacrifices the current pairing and possible
                        // fragments. Regress observed returns by phase and preserve the
                        // money needed for recovery if this is a paid offer.
                        if(s.difficulty>=0 && !String.IsNullOrEmpty(s.nextSkull)){
                            float future=close<=1?.20f:close==2?.51f:close==3?.84f:1;
                            float confidence;
                            float trust=Math.Min(1.1f,.55f+.055f*s.difficulty);
                            hold+=trust*OpeningEvidence.Team(s.skull,s.nextSkull,future,out confidence);
                            float experience=confidence;
                            if(close==1&&style=="auto"){
                                float keep=.60f*Math.Max(0,1-s.items.Length/12f);
                                hold+=keep*OpeningEvidence.Route(s.skull,s.nextSkull,s.difficulty);
                                take+=keep*OpeningEvidence.Route(data[1],s.nextSkull,s.difficulty);
                                alt+=keep*OpeningEvidence.Route(s.skull,data[1],s.difficulty);
                            }
                            take+=trust*OpeningEvidence.Team(data[1],s.nextSkull,future,out confidence);
                            float firstConfidence=confidence;
                            alt+=trust*OpeningEvidence.Team(s.skull,data[1],future,out confidence);
                            float steadiness=13*Math.Min(1,proportion+.15f);
                            take-=steadiness*Math.Max(0,experience-firstConfidence);
                            alt-=steadiness*Math.Max(0,experience-confidence);
                        }
                        if(!String.IsNullOrEmpty(s.nextSkull)){
                            hold+=Conversion(s,s.skull,s.nextSkull);
                            take+=Conversion(s,data[1],s.nextSkull);
                            alt+=Conversion(s,s.skull,data[1]);
                        }
                        float before=Math.Max(take,alt)-hold;
                        string projection="";
                        if(!String.IsNullOrEmpty(s.nextSkull) && (s.awakenCost>0||Grade(s.rank)==3) && (s.otherCost>0||Grade(s.otherRank)==3)){
                            bool magnet=s.tech!=null&&Array.IndexOf(s.tech,"BoneParticleMagnetoscope")>=0;
                            var futureRank=FutureRanks.Project(magnet,close,s.stage,s.path,s.bones,Grade(s.rank),Grade(s.otherRank),Grade(data[4]),cost==0&&s.canSalvage[i]);
                            if(futureRank.support>0){
                                hold+=futureRank.hold;take+=futureRank.replaceActive;alt+=futureRank.replacePartner;
                                projection=String.Format(System.Globalization.CultureInfo.InvariantCulture," / future +{0:F1} +{1:F1} +{2:F1} / seeds {3}",futureRank.hold,futureRank.replaceActive,futureRank.replacePartner,futureRank.support);
                            }
                        }
                        float adv=Math.Max(take,alt)-hold;b.empirical=adv-before;
                        b.marginal=adv;b.reason="compare skull pairs";
                        b.extra="hold "+Math.Round(hold)+" / replace active "+Math.Round(take)+" / replace other "+Math.Round(alt)+projection;
                        if(String.IsNullOrEmpty(s.nextSkull)||adv>=(cost>0?13:7)){
                            b.switchFirst=!String.IsNullOrEmpty(s.nextSkull)&&alt>take;
                            b.value=85+adv-(cost>0?9:0);
                        }else if(cost==0&&s.canSalvage[i]){
                            b.value=kit.gh&&s.bones<30?92:58;
                            b.action="bones "+data[1];b.discard=true;b.reason="fund awakening";
                        }
                    }else{
                        bool usableCompanion;b.marginal=CompareCompanion(s,data[1],data[4],kit.m,b,out usableCompanion);
                        float expense=quartz?0:cost*StockOutlook.GoldValue(s,s.gold-reserve);
                        if(usableCompanion&&b.marginal>4+expense&&(!quartz?s.gold-cost>=reserve:true)){
                            b.value=74+b.marginal-expense;b.reason="quintessence";
                        }
                        else if(cost==0&&s.canSalvage[i]&&b.marginal<=0){b.discard=true;b.action="salvage "+data[1];b.value=45;b.reason="healing from spare";}
                    }
                    CompareDiscard(s,i,b,data,kit,ref sequence);
                 }else if(kind=="Arachne"){
                    if(sequence==null)sequence=new Evolutions(s);
                    Evolutions.Result plan=sequence.Solve(s.bones);
                    if(plan.spent>0){
                        bool shift=sequence.OtherFirst(plan);
                        b.value=245;b.action="awaken "+(shift?s.nextSkull:s.skull);b.reason="allocate fragments to both skulls";
                        b.price=shift?s.otherCost:s.awakenCost;b.currency="Bone";b.switchFirst=shift;
                        b.marginal=plan.gain;b.extra="steps "+plan.first+"+"+plan.second+" / cost "+plan.spent;
                    }
                }else if(kind=="HealthAuxiliaryEquipment"){
                    EstimateBlessing(s,b,ref sequence);
                }else if(kind=="PurchasableCurrency"){
                    EstimateWallet(s,b,ref sequence);
                }else if(kind=="PurchasablePotion"||kind=="Potion"||kind=="DroppedPotion"){
                    int healing=0;string[] words=stock.Split('|');
                    if(words.Length==2&&words[0]=="Heal")Int32.TryParse(words[1],out healing);
                    float useful=Math.Min(Math.Max(0,s.maxHp-s.hp),healing>0?healing:s.maxHp*.20f);
                    float loss=cost>0?cost*StockOutlook.GoldValue(s,s.gold-cost):0;
                    b.restoration=healing>0?healing:0;b.action="potion";b.marginal=104*useful/Math.Max(1,s.hp+s.shield)-loss;
                    b.reason=useful==0?"at full health":"recover missing health";
                    if(useful>0&&cost>=0&&(!quartz||cost==0)&&balance>=cost&&b.marginal>0)b.value=cost>0?119+Math.Min(b.marginal,65):298;
                }else if(kind=="AbilityBuffDisplay"){
                    b.action="food";b.reason="healing";
                    if(cost<=s.gold && proportion<(close>=5?.98f:.84f))b.value=proportion<.55f?370:proportion<.71f?210:99;
                }else if(kind=="CollectorReroll"){
                    b.reason="search missing synergy";b.action="refresh";
                    int budget=s.gold-reserve;
                    if(budget>=cost && t-birth>55 && cost>0)outlook.Estimate(s,kit,b,"",budget);
                }else if(kind=="DroppedRandomInscriptionItemBox"){
                    b.action="inscription draw";b.reason="no visible inscription";
                    if(cost==0)b.value=220;
                    else if(currency=="Gold" && s.gold-reserve>=cost && stock.StartsWith("Mystery|"))
                        outlook.Estimate(s,kit,b,stock.Substring(8),s.gold-reserve);
                }else if(kind=="SuperInscriptionBox" && cost==0){
                    string glyph=stock.StartsWith("Tuned|")?stock.Split('|')[1]:"";
                    int k=Idx(glyph);
                    float worth=kit.KeyValue(k,kit.count[k])-kit.KeyValue(k,0);
                    b.action="enhance "+glyph;b.reason="max inscription";b.marginal=worth;
                    b.value=170+Math.Min(95,worth*.5f);
                }else if(kind=="InscriptionSynthesisEquipmentSlot"){
                    string old=stock.StartsWith("Inscription|")?stock.Split('|')[1]:"";
                    float gain;string want=kit.BestGlyph(old,fixedKeys,out gain);
                    b.action="glyph "+want;b.extra=want;b.marginal=gain;b.reason="reach inscription breakpoint";
                    if(gain>=12 && !fixedGlyphs.Contains(id) && balance>=cost && (quartz||balance-cost>=reserve||gain>92)){
                        b.value=92+gain-Math.Min(43,cost*.013f);
                    }
                }else if(kind=="Gate"||kind=="BossGate"||kind=="Elevator"){
                    var door=s.mapKinds[i];b.action="gate "+door;b.extra=door;
                    if(kind=="Gate" && !ExitOnMap(s,i) || s.bounds!=null && s.bounds.Length==4 && (X(s,i)<s.bounds[0]-2 || X(s,i)>s.bounds[2]+2)){
                        b.reason="outside current area";offers[id]=b;continue;
                    }
                    b.value=String.IsNullOrEmpty(door)?1:5;b.reason="route";
                    if(door=="Grave"){
                        if(sequence==null)sequence=new Evolutions(s);
                        string proof;float benefit=sequence.Marginal(s,out proof);
                        b.marginal=benefit;b.reason=proof;
                        b.value+=String.IsNullOrEmpty(s.nextSkull)?33:Math.Min(44,8+benefit*1.68f);
                    }
                    if(door=="Chest")b.value+=kit.count[25]<2?26:kit.len<6?20:14;
                    if(door=="Normal")b.value+=s.gold<500*close?16:4;
                    if(door=="Adventurer"||door=="Boss"||door=="Terminal")b.value+=17;
                }else continue;
                if(cost>0&&b.kind=="DroppedGear"&&balance-cost<reserve&&!quartz&&b.marginal<95){
                    b.reason="reserve food";b.value=-100;
                }
                offers[id]=b;
            }
            BudgetBasket(s,kit,shopping,fixedKeys);ConsiderWallet(s);
            RestoreSet(s,kit);PriceLiquidation(s);CoordinateCopy(s,kit);
        }
        static int Glyph(State s,int i,Bid b){
            int id=s.objectIds[i];
            if(id!=glyphId){glyphId=id;startGlyph=t;lastGlyph=t-20;inscriptionTarget=b.extra;}
            var data=(s.stock[i]??"").Split('|');string current=data.Length>2?data[2]:"";
            string already=data.Length>1?data[1]:"";
            Why="glyph "+inscriptionTarget+" saw "+current+" held "+already;
            if(already==inscriptionTarget||t-startGlyph>500){fixedGlyphs.Add(id);refreshed=-100;return 0;}
            if(t-lastGlyph<10)return 0;
            lastGlyph=t;
            if(current==inscriptionTarget&&current!=""){
                int key=DoUse();
                if(key!=0){
                    LogChoice(s,b.action,true);
                    waitLoot=t+28;
                }
                return key;
            }
            return Up;
        }
        static int Replacement(State s){
            int k=s.menuIndex;int dt=t-uiStart;
            if(selectedSlot<0||selectedSlot>8||dt>175)return Pulse(Cancel,8);
            if(k<0||dt<10||dt%8!=0)return 0;
            if(k==selectedSlot)return Use|OK;
            int col=k%3,row=k/3,c=selectedSlot%3,r=selectedSlot/3;
            if(dt>=88)return (dt%40<19?R:Down);
            if(col!=c)return col>c?L:R;
            return row>r?Up:Down;
        }
    }
}
