using System;
using UnityEngine;
using System.Collections.Generic;
namespace SkulGym {
    internal static partial class Pilot {
        static int audience=-1,visited,npcAt=-1,issuedAt=-1,issuedFor=-1;
        static readonly Dictionary<int,int> castleAttempts=new Dictionary<int,int>();
        static int Greeting(State s){
            if(audience!=s.room||t==0||npcAt>t){
                audience=s.room;visited=0;npcAt=t;issuedAt=-900;issuedFor=0;castleAttempts.Clear();
            }
            if(s.rescued==0||s.footY< -8||!Has(s.map,"DemonCastle")||t-npcAt>4300)return -1;
            int partner=-1,flag=0,pick=-1;
            float dist=999;
            for(int i=0;i<s.objectCount;i++){
                if(Usable(s,i)==0||s.prices[i]!=0)continue;
                string kind=s.objectNames[i].Split('/')[0];
                int slot=kind=="Fox"?1:kind=="Ogre"?2:0;
                if(slot>0&&(s.rescued&slot)!=0 && (visited&slot)==0){
                    if(slot==1&&!String.IsNullOrEmpty(s.nextSkull) ||slot==2&&s.items.Length>0)continue;
                    float gap=Math.Abs(X(s,i)-s.footX);
                    if(gap<dist){dist=gap;partner=i;flag=slot;}
                }else if(kind=="DroppedGear"&&s.stock[i]!=null){
                    var data=s.stock[i].Split('|');
                    if(data.Length<5||data[1]=="Skul")continue;
                    if(data[0]=="Weapon"&&String.IsNullOrEmpty(s.nextSkull) || data[0]=="Item"&&s.items.Length<9)pick=i;
                }
            }
            int target=pick>=0?pick:partner;
            if(t-issuedAt<140 && pick<0){Why="wait for ally gift";return 0;}
            if(target<0)return -1;
            float dx=X(s,target)-s.footX,dy=Y(s,target)-s.footY;
            string action=pick>=0?"receive "+s.stock[target]:"visit "+s.objectNames[target].Split('/')[0];
            Why=action;
            if(!Popup(s,target)){
                if(Math.Abs(dx)>.14f)return Dir(dx);
                if(dy>1.22f&&s.grounded&&(priorKey&Jump)==0)return Jump;
                return t%90<25?R:L;
            }
            if(t-issuedAt<22)return 0;
            int key=DoUse();if(key==0)return 0;
            int id=s.objectIds[target];
            int n;castleAttempts.TryGetValue(id,out n);
            castleAttempts[id]=++n;
            if(n>3){if(pick<0)visited|=flag;return -1;}
            if(pick<0){
                // First conversation grants the free gift. Extra paid visits
                // and decorative construction are separate commitments.
                visited|=flag;issuedFor=flag;
            }
            issuedAt=t;
            offers.Clear();
            offers[id]=new Bid{id=id,index=target,kind="CastleService",action=action,price=0,offer=s.stock[target],reason="earned castle ally",value=100};
            LogChoice(s,action,true);
            return key;
        }
    }
}
