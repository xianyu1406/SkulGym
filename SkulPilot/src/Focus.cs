using System;
using System.Collections.Generic;
using UnityEngine;
namespace SkulGym {
    public sealed partial class State {
        public int focusTarget,restorationEvents,contactChecks,contactMoves,contactRecoveries;
        public string focusEvidence;
        public float supportConfidence;
    }
    // Within-encounter online credit assignment. Measure actions associated with allies recovering health.
    // The signature uses an animation as a categorical observation; its literal name never determines its role.
    internal class OpponentMemory {
        class Actor {
            public int n,seen,episode=-1,gained,from;
            public float hp,loss,healing,max;
            public string pose="";
            public Dictionary<string,int> ticks=new Dictionary<string,int>();
            public Dictionary<string,int> votes=new Dictionary<string,int>();
        }
        Dictionary<int,Actor> units=new Dictionary<int,Actor>();
        int events,last=-1000,leader;
        float confidence;
        string evidence="";
        public void Start(){units.Clear();events=leader=0;last=-1000;confidence=0;evidence="";}
        static void Count(Dictionary<string,int> dict,string key){
            int value;dict.TryGetValue(key,out value);dict[key]=value+1;
        }
        public void Observe(State s){
            int alive=0;bool healed=false;
            for(int j=0;j<s.enemyCount;j++){
                int k=j*13,id=s.enemyIds[j];
                float hp=s.enemies[k+4],max=s.enemies[k+5];
                if(max<120||s.enemies[k+7]>4||hp<.01f||s.enemies[k+8]<.02f)continue;
                Actor a;
                if(!units.TryGetValue(id,out a))units[id]=a=new Actor{hp=hp,max=max,seen=s.frame,from=s.frame};
                string pose=s.enemyMotionClips[j]??"";
                if(a.seen+6>=s.frame){
                    float diff=hp-a.hp;
                    if(diff>Math.Max(8,.006f*max)){a.gained=s.frame;healed=true;a.healing+=diff;}
                    if(diff<0)a.loss-=diff;
                }
                if(pose!=a.pose){a.pose=pose;a.from=s.frame;}
                a.seen=s.frame;a.hp=hp;a.max=max;a.n++;alive++;
                if(!String.IsNullOrEmpty(pose))Count(a.ticks,pose);
            }
            if(healed&&alive>=2&&s.frame-last>=8){
                last=s.frame;events++;
                int best=0;float quality=0;string key="";
                foreach(var pair in units){
                    var a=pair.Value;
                    if(a.seen==s.frame&&a.gained!=s.frame&&a.pose.Length>0&&s.frame-a.from>=2)Count(a.votes,a.pose);
                    if(a.seen!=s.frame)continue;
                    foreach(var vote in a.votes){
                        int hits=vote.Value;
                        if(hits<2)continue;
                        float support=(hits+1f)/(events+2f);
                        float prior=(a.ticks[vote.Key]+5f)/(a.n+10f);
                        float score=support*(1-.65f*prior)*(1-1f/(hits+1));
                        if(hits>=3&&score>quality){quality=score;best=pair.Key;key=vote.Key;}
                    }
                }
                if(quality>.25f){leader=best;confidence=quality;evidence=key;}
            }
            s.restorationEvents=events;s.focusTarget=leader;s.focusEvidence=evidence;s.supportConfidence=confidence;
        }
        // Sustained damage that is immediately healed is not progress. Move
        // into the partner's skill range when a distant rotation cannot gain ground.
        public float AttackRange(State s,int i,float nominal){
            Actor a;
            if(!units.TryGetValue(s.enemyIds[i],out a)||a.loss<.22f*a.max||a.healing<.15f*a.max||
                s.frame-a.gained>510 || a.n<180)return nominal;
            float offset=a.healing/Math.Max(1,a.loss);
            float strength=Math.Min(1,Math.Max(0,(offset-.35f)/.45f))*Math.Min(1,a.healing/(.45f*a.max));
            return Math.Max(1.04f,nominal-(nominal-1.04f)*strength);
        }
        public float Bias(State s,int i){
            int k=i*13,id=s.enemyIds[i];Actor a;
            if(!units.TryGetValue(id,out a)||a.max<120)return 0;
            // Interruption value is higher for a caster sustaining a whole group.
            if(id==leader&&s.frame-last<1720&&s.enemies[k+12]==0)
                return Math.Min(48,17+confidence*34)*(a.pose==evidence?1.14f:1);
            float hp=a.hp/a.max;
            if(s.enemies[k+7]!=2&&s.enemies[k+7]!=3)return 0;
            return (1-hp)*(1-hp)*15+(hp<.14f?9:0)+(a.loss>0&&hp<.56f?3:0);
        }
    }
    internal static partial class Pilot {
        static OpponentMemory opponents=new OpponentMemory();
    }
}
