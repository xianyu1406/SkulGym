using System;
using System.Linq;
using System.IO;
using System.Collections.Generic;
using Singletons;
using Data;
using UnityEngine;
using Hardmode.Darktech;
using HarmonyLib;
using Level.BlackMarket;

namespace SkulGym {
    [Serializable] internal sealed class Progress {
        public int darkQuartz=0,rescued=0;
        public string[] unlocked=new string[0];
    }
    // Only read the AI's own last committed balance and merchant receipts.
    internal static class Profile {
        static Progress prior=new Progress();
        internal static Command configuring;
        internal static void ApplyAfterCastleUnlock(){
            // The castle activates technology from earlier tiers on initialization.
            // Reapply the selected subset once, before control passes to the player.
            if(configuring!=null)ApplyTech(configuring);
        }
        static HashSet<string> acquired=new HashSet<string>();
        static string[] table=new string[0],available=new string[0];
        internal static void NativeGears(CampaignView view){
            acquired.Clear();foreach(string key in view.unlocked)acquired.Add(key);
            available=view.tech;
        }
        internal static void LoadGears(){
            var dir=Environment.GetEnvironmentVariable("PILOT_LOG");
            if(String.IsNullOrEmpty(dir))return;
            string file=Path.Combine(dir,"start.json");
            if(!File.Exists(file))return;
            prior=JsonUtility.FromJson<Progress>(File.ReadAllText(file));
            foreach(string pair in prior.unlocked){
                string[] z=pair.Split('|');
                if(z.Length!=2||z[0].Length>50||z[1].Length>90)throw new ArgumentException("Bad gear record.");
                GameData.Gear.SetUnlocked(z[0],z[1],true);
                if(!GameData.Gear.IsUnlocked(z[0],z[1]))throw new InvalidOperationException("Unlock readback");
                acquired.Add(pair);
            }
        }
        internal static void LoadWallet(){GameData.Currency.darkQuartz.balance=prior.darkQuartz;Rescues.Restore(prior.rescued);}
        internal static bool Permitted(DarktechData.Type type,int selected){return (selected & (1<<(int)type))!=0;}
        internal static void ApplyTech(Command c){
            var rows=new List<string>();var legal=new HashSet<string>();
            var mgr=Singleton<DarktechManager>.Instance;
            if(mgr!=null){
                var levels=mgr.darkTechByLevels;
                for(int i=0;i<levels.Length;i++){
                    var types=levels[i].types;if(types==null)continue;
                    foreach(var t in types){
                        rows.Add(i+"|"+(int)t+"|"+t);
                        if(c.difficulty>=0&&i<=GameData.HardmodeProgress.clearedLevel)legal.Add(t.ToString());
                    }
                }
                foreach(DarktechData.Type t in Enum.GetValues(typeof(DarktechData.Type))){
                    bool chosen=legal.Contains(t.ToString())&&Permitted(t,c.techMask);
                    GameData.HardmodeProgress.unlocked.SetData(t,chosen);
                    GameData.HardmodeProgress.activated.SetData(t,chosen);
                }
            }
            table=rows.ToArray();available=legal.ToArray();
        }
        internal static void Unlock(string type,string name){
            if(!GameData.Gear.IsUnlocked(type,name))return;
            acquired.Add(type+"|"+name);
        }
        internal static void Observe(State s){
            s.unlocked=acquired.ToArray();
            if(s.frame==0||s.frame%1200==0) {s.techTable=table;s.availableTech=available;}
        }
    }
    internal static class MarketSensor {
        static readonly System.Reflection.FieldInfo price=AccessTools.Field(typeof(InscriptionSynthesisEquipmentSlot),"_price");
        static readonly System.Reflection.FieldInfo display=AccessTools.Field(typeof(InscriptionSynthesisEquipmentSlot),"_display");
        static readonly System.Reflection.FieldInfo idx=AccessTools.Field(typeof(InscriptionSynthesisEquipmentSlot),"_currentIndex");
        static readonly System.Reflection.FieldInfo keys=AccessTools.Field(typeof(InscriptionSynthesisEquipmentSlot),"_keys");
        static readonly System.Reflection.FieldInfo coin=AccessTools.Field(typeof(InscriptionSynthesisEquipmentSlot),"_selectCurrency");
        static readonly System.Reflection.FieldInfo tunedKey=AccessTools.Field(typeof(DCDefense.SuperInscriptionBox),"_key");
        static readonly System.Reflection.FieldInfo tunedIcon=AccessTools.Field(typeof(DCDefense.SuperInscriptionBox),"_inscriptionDisplay");
        static readonly System.Reflection.FieldInfo glyphBoxKey=AccessTools.Field(typeof(Level.DroppedRandomInscriptionItemBox),"_key");
        static readonly System.Reflection.FieldInfo glyphBoxIcon=AccessTools.Field(typeof(Level.DroppedRandomInscriptionItemBox),"_inscriptionDisplay");
        static readonly System.Reflection.FieldInfo meal=AccessTools.Field(typeof(Chef),"_price");
        static readonly System.Reflection.PropertyInfo reroll=AccessTools.Property(typeof(CollectorReroll),"cost");
        static readonly System.Reflection.FieldInfo hpCost=AccessTools.Field(typeof(HealthAuxiliaryEquipment),"_cost");
        static readonly System.Reflection.FieldInfo hpLevel=AccessTools.Field(typeof(HealthAuxiliaryEquipment),"_currentIndex");
        static readonly System.Reflection.FieldInfo change=AccessTools.Field(typeof(HealthAuxiliaryEquipment),"_statValues");
        static readonly System.Reflection.FieldInfo hpMax=AccessTools.Field(typeof(HealthAuxiliaryEquipment),"_maxIndex");
        static readonly System.Reflection.FieldInfo second=AccessTools.Field(typeof(ManufacturingMachineInteractive),"_price");
        internal static void Read(State s,InteractiveObject obj,int i){
            if(obj is HealthAuxiliaryEquipment){
                s.prices[i]=(int)hpCost.GetValue(obj);s.currency[i]="Bone";
                int level=(int)hpLevel.GetValue(obj);
                float[] stats=change.GetValue(obj) as float[];
                s.stock[i]="Tech|"+obj.name+"|"+level+"|"+(int)hpMax.GetValue(obj);
                if(stats!=null&&level>=0&&level<stats.Length){
                    s.stock[i]+="|"+stats[level].ToString("G5",System.Globalization.CultureInfo.InvariantCulture);
                    if(level+1<stats.Length)s.stock[i]+="|"+stats[level+1].ToString("G5",System.Globalization.CultureInfo.InvariantCulture);
                }
            }
            VisibleOffer.Observe(s,obj,i);
            FieldService.Read(s,obj,i);
            var extra=obj as Level.DroppedPurchasableReward;
            if(extra!=null){s.prices[i]=extra.price;s.currency[i]=extra.priceCurrency.ToString();}
            if(obj is DCDefense.SuperInscriptionBox){
                var icon=tunedIcon.GetValue(obj) as SpriteRenderer;
                if(icon && icon.enabled && icon.gameObject.activeInHierarchy && icon.sprite)
                    s.stock[i]="Tuned|"+tunedKey.GetValue(obj).ToString();
            }
            if(obj is Level.DroppedRandomInscriptionItemBox){
                var art=glyphBoxIcon.GetValue(obj) as SpriteRenderer;
                if(art&&art.enabled&&art.gameObject.activeInHierarchy&&art.sprite)s.stock[i]="Mystery|"+glyphBoxKey.GetValue(obj).ToString();
            }
            if(obj is Characters.Abilities.AbilityBuffDisplay){
                var dish=obj.GetComponentInParent<Characters.Abilities.AbilityBuff>();
                if(dish!=null){s.prices[i]=dish.price;s.stock[i]="Food|"+dish.name;s.currency[i]="Gold";}
            }
            if(obj is ManufacturingMachineInteractive)s.prices[i]=(int)second.GetValue(obj);
            var slot=obj as InscriptionSynthesisEquipmentSlot;
            if(slot!=null){
                s.prices[i]=(int)price.GetValue(slot);
                s.currency[i]=coin.GetValue(slot)==GameData.Currency.gold?"Gold":"DarkQuartz";
                string displayKey="";
                var spr=display.GetValue(slot) as SpriteRenderer;
                if(slot.popupVisible && spr!=null && spr.sprite!=null && spr.enabled && spr.gameObject.activeInHierarchy){
                    var list=keys.GetValue(slot) as System.Collections.IList;
                    int n=(int)idx.GetValue(slot);
                    if(list!=null && n>=0 && n<list.Count)displayKey=list[n].ToString();
                }
                s.stock[i]="Inscription|"+(slot.selected.HasValue?slot.selected.Value.ToString():"")+"|"+displayKey;
            }
            if(obj is CollectorReroll)s.prices[i]=(int)reroll.GetValue(obj,null);
            if(obj.transform.parent!=null&&obj.transform.parent.name.IndexOf("Chef",StringComparison.OrdinalIgnoreCase)>=0){
                var chef=obj.GetComponentInParent<Chef>();
                if(chef!=null)s.prices[i]=(int)meal.GetValue(chef);
            }
        }
    }
}
