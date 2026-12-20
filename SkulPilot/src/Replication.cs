using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace SkulGym {
    internal static partial class Pilot {
        // A one-room, read-only prediction followed by ordinary game inputs.
        // Slot transport is useful only when replacing an item now would
        // improve the current kit. A free spare must be physically present.
        sealed class CopyJob {
            public InventoryRoute route;
            public int id,room,start,depth,changed,spareId,goal,at;
            public string target;
            public bool cancel;
            public float advantage;
        }
        static CopyJob copyJob;
        static int priorCopy,copyRoom=-1,copyAt,copyStart,copyObject;
        static string predictedCopy;
        static HashSet<int> priorDrops;
        static void NewReplica(){
            copyJob=null;priorCopy=0;copyRoom=-1;predictedCopy=null;priorDrops=null;
        }
        static int CopySlot(State s){
            int stage=Chapter(s);
            if(stage<1||stage>5||s.items==null||s.slots==null||s.slots.Length!=9)return -1;
            int p=SlimeSlot.Predict(s.seed,stage+(s.difficulty>=0?8:2),s.stage,s.path,s.items.Length);
            return p>=0&&p<9&&!String.IsNullOrEmpty(s.slots[p])?p:-1;
        }
        static void TrackCopy(State s,Bid b){
            if(b==null||b.kind!="MagicalSlime")return;
            var p=CopySlot(s);if(p<0)return;
            predictedCopy=s.slots[p].Split('|')[0];copyAt=p;copyStart=t;copyRoom=s.room;copyObject=b.id;
            priorDrops=new HashSet<int>(s.objectIds);
            b.extra=(b.extra??"")+" / expected "+predictedCopy+" at "+p;
        }
        static void CopyReadback(State s){
            if(predictedCopy==null)return;
            if(copyRoom!=s.room||t-copyStart>1500||t<copyStart){
                predictedCopy=null;priorDrops=null;return;
            }
            // A match is only a candidate. Offline auditing must still exclude
            // coincident chest openings and multiple possible duplicate items.
            for(int i=0;i<s.objectCount;i++){
                if(priorDrops.Contains(s.objectIds[i])||s.stock[i]==null||!s.stock[i].StartsWith("Item|"))continue;
                priorDrops.Add(s.objectIds[i]);
                LogChoice(s,"candidate drop "+s.stock[i].Split('|')[1]+" / expected "+predictedCopy+" at "+copyAt+" via "+copyObject,true);
            }
        }
        static int FreeSpare(State s,string key,int required){
            int best=-1;float cost=float.PositiveInfinity;
            for(int j=0;j<s.objectCount;j++){
                if(Usable(s,j)<=0||s.prices[j]!=0||!s.objectNames[j].StartsWith("DroppedGear/")||
                   s.stock[j]==null||!s.stock[j].StartsWith("Item|"))continue;
                string item=s.stock[j].Substring(5);
                if(required!=0&&s.objectIds[j]!=required||key!=null&&key!=item)continue;
                if(key==null&&(Array.IndexOf(s.slots,item)>=0||item.Contains("|Omen|")||Consequences.Fraction(item.Split('|')[0])<1))continue;
                if(!Popup(s,j)&&!nav.SupportsDrop(X(s,j),Y(s,j),s))continue;
                float dist=Math.Abs(X(s,j)-s.footX)+Math.Abs(Y(s,j)-s.footY)*1.5f;
                if(dist>=cost)continue;
                cost=dist;best=j;
            }
            return best;
        }
        static CopyJob ConsiderCopy(State s,Kit kit,Bid slime){
            int p=CopySlot(s);
            if(p<0||kit.len<=0||kit.pieces[p]==null||slime.value<=0)return null;
            var gains=new float[9];int replace;
            for(int j=0;j<9;j++){
                var item=kit.pieces[j];
                if(item==null)continue;
                gains[j]=kit.Gain(item,out replace);
                if(j!=p&&(item.sustained<1||s.slots[j].Contains("|Omen|")))gains[j]=0;
            }
            slime.extra="predicted "+p+" "+kit.pieces[p].name+" / gain "+gains[p].ToString("F1",CultureInfo.InvariantCulture);
            if(kit.len!=9||s.items.Length!=9||kit.pieces[p].sustained<1||s.slots[p].Contains("|Omen|"))return null;
            int j0=FreeSpare(s,null,0);
            if(j0<0){slime.extra+=" / no free spare";return null;}
            int held;
            if(skip.TryGetValue(s.objectIds[j0],out held)&&held>t)return null;
            // Price the round trip, loss of sustained effects and time in menus.
            float dist=Math.Abs(X(s,j0)-s.footX)+1.5f*Math.Abs(Y(s,j0)-s.footY);
            float detour=nav.ApproachDetour(s,X(s,j0),Y(s,j0));
            float cost=6+Math.Max(0,detour+dist-2)*1.75f;
            float net;int q=InventoryRoute.Best(gains,p,cost,out net);
            if(q<0||q==p||s.slots[p]==s.slots[q])return null;
            var spare=s.stock[j0].Substring(5);
            // Lowest interim loss first. The second step always disposes of
            // neither item: only free on-screen exchanges are permitted.
            var swap=new Piece(spare.Split('|'),0,kit.m,s);
            var old=kit.Set(p,swap);float atP=kit.Score();kit.Set(p,old);
            old=kit.Set(q,swap);float atQ=kit.Score();kit.Set(q,old);
            if(Math.Max(atP,atQ)<kit.baseScore-net*3&&s.hp<s.maxHp*.45f)return null;
            return new CopyJob{route=new InventoryRoute(s.slots,atP>atQ?p:q,atP>atQ?q:p,spare),
                id=slime.id,room=s.room,start=t,changed=t,spareId=s.objectIds[j0],target=s.slots[q],goal=q,at=p,advantage=net};
        }
        static void CoordinateCopy(State s,Kit kit){
            var j=copyJob;
            if(j!=null&&(s.room!=j.room||t<j.start)){copyJob=null;j=null;}
            Bid slime=null;
            foreach(var b in offers.Values)if(b.kind=="MagicalSlime"&&b.value>0&&
                !attempts.ContainsKey(b.id)&&(j==null||j.id==b.id)){slime=b;break;}
            if(j==null){
                if(slime==null||slime.id==priorCopy||s.combat||!s.cleared||requestedBack!=null)return;
                j=ConsiderCopy(s,kit,slime);
                if(j==null)return;
                copyJob=j;priorCopy=j.id;
            }
            int depth=j.route.Read(s.slots);
            if(depth!=j.depth){j.changed=t;j.depth=depth;}
            if(depth<0||t-j.start>1450){
                LogChoice(s,depth<0?"recalculate after inventory changed":"inventory recovery expired",true);copyJob=null;return;
            }
            if(depth==3){
                if(slime!=null&&s.slots[j.at]==j.target&&CopySlot(s)==j.at){
                    slime.extra="confirmed exchange from "+j.goal+" to "+j.at+" / "+j.target;
                    slime.value=Math.Max(slime.value,620);
                    LogChoice(s,"confirmed slot exchange "+j.at,true);
                }
                copyJob=null;return;
            }
            if(slime==null||s.combat||t-j.changed>380||t-j.start>920)j.cancel=true;
            int slot;string needed=j.route.Next(depth,j.cancel,out slot);
            if(needed==null){copyJob=null;return;}
            int k=FreeSpare(s,needed,depth==0?j.spareId:0);
            // Suppress the service during an unconfirmed exchange.
            if(slime!=null){slime.value=-100;slime.reason="pending inventory readback";}
            if(k<0){
                if(depth==0){copyJob=null;return;}
                // A displaced item takes a few frames to become interactive.
                // Do not trigger a gate or salvage it while waiting.
                if(t-j.changed<135)foreach(var b in offers.Values)b.value=-100;
                return;
            }
            var id=s.objectIds[k];
            if(depth>0)skip.Remove(id);
            offers[id]=new Bid{id=id,index=k,offer=s.stock[k],kind="DroppedGear",replace=slot,
                price=0,currency="Gold",reason=j.cancel?"recover original set":"reversible inventory exchange",
                extra="step "+depth+" / slot "+j.at+" / wanted "+j.target,
                action="Item "+needed.Split('|')[0],value=900,marginal=j.advantage};
        }
    }
}
