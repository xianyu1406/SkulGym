using System;
using System.IO;
using UnityEngine;
namespace SkulGym {
    public sealed partial class State {
        public float dangerNow,dangerAtExpiry,protectionGain;
        public int delayProposals,delayAdjustments,rescheduledBursts,threatAvoided,availableWindow;
    }
    internal static partial class Pilot {
        sealed partial class Timeline {
            ImpactForecast exposure;
            float[] frameInput=new float[79],intervals=new float[6],curve=new float[49];
            int delayedTo=-1,originalSide,pendingRoom=-1,delayCount,dueCount,offered,passed,consulted;
            void OpenClock(string file){
                delayedTo=-1;pendingRoom=-1;exposure=null;delayCount=dueCount=offered=passed=consulted=0;
                if(!DecisionStudy.Do(3)||String.IsNullOrEmpty(file))return;
                var p=Path.Combine(Path.GetDirectoryName(file),"impact_time.json");
                if(!File.Exists(p))return;
                exposure=JsonUtility.FromJson<ImpactForecast>(File.ReadAllText(p));exposure.Prepare();
            }
            void EstimateClock(State s){
                int t0=s.frame;var row=history[t0%12];int k=45;
                Array.Copy(row,frameInput,40);
                frameInput[40]=Unit2(s.shield/24);frameInput[41]=Unit2(s.maxHp/400);frameInput[42]=Unit2(s.bodyHeight/2.3f);
                frameInput[43]=Unit2(s.halfWidth/.66f);frameInput[44]=Unit2(s.difficulty/10f);
                for(int n=0;n<2;n++){
                    int ago=n==0?3:9;int at=(t0-ago+12)%12;
                    bool present=times[at]==t0-ago;
                    foreach(int slot in exposure.tracked)frameInput[k++]=present?row[slot]-history[at][slot]:0;
                }
                long started=DecisionStudy.Enter();Components.forecasts++;exposure.Estimate(frameInput,intervals);exposure.Clock(intervals,curve);
                DecisionStudy.Exit(3,started);consulted++;
                s.availableWindow=Math.Max(4,Math.Min(35,DodgeSpan(s)));
                DecisionStudy.Clock(curve,s.availableWindow);s.dangerNow=curve[3];s.dangerAtExpiry=curve[s.availableWindow+7]-curve[s.availableWindow];
            }
            internal void TimingReport(State s){
                s.delayProposals=offered;s.delayAdjustments=delayCount;s.rescheduledBursts=dueCount;s.threatAvoided=passed;
            }
            internal int Retime(State s,int key,int previous){
                if(!active||exposure==null||End||s.blocked||s.dialogue||!s.dashReady||s.invulnerability||s.evasion||
                   s.hp<=0||s.frame<12||s.enemyCount==0||(key&(Use|OK|Cancel|Down))!=0||nav.InFlight(s)||nav.Crossing(s)){
                    delayedTo=-1;return key;
                }
                if(s.room!=pendingRoom)delayedTo=-1;
                bool proposal=(key&Dash)!=0 && lastDodge==t;
                if(!proposal&&delayedTo<0)return key;
                EstimateClock(s);
                int span=s.availableWindow;
                float guard=Unit2((s.hp+s.shield)/Math.Max(1,s.maxHp));
                float price=(1-guard)*.9f+.55f*(1-SpareLife(s));
                if(delayedTo>=0){
                    bool due=t>=delayedTo||s.dangerNow>.068f||s.predictedLoss>0&&s.dodgeLead<=3;
                    if(!due&&!proposal)return key;
                    if(due){
                        delayedTo=-1;
                        if(!proposal&&curve[span]<.024f){passed++;return key;}
                        if((priorKey&Dash)!=0)return key;
                        lastDodge=t;dueCount++;s.policyAction=Why="protect impact window";
                        return Dash|(proposal?(key&(L|R)):originalSide);
                    }
                }
                if(!proposal)return key;
                offered++;
                if(s.dangerNow>=.065f || s.predictedLoss>0&&s.dodgeLead<=3 || s.retaliationTime>0 || !s.grounded)return key;
                float gain;
                int offset=ImpactForecast.Start(curve,span,Math.Min(10,span-1),price,out gain);
                DecisionStudy.Offset(offset);s.protectionGain=gain;
                if(offset<2||gain<.023f+.35f*curve[span]||curve[offset]>.032f){
                    delayedTo=-1;return key;
                }
                // Preserve the real last dash clock. Reconsider every frame and
                // never push the original deadline forward on renewed proposals.
                delayCount++;
                int target=t+offset;
                delayedTo=delayedTo<0?target:Math.Min(delayedTo,target);
                pendingRoom=s.room;originalSide=key&(L|R);lastDodge=previous;
                if(lastAttempt==t){protectionStarts--;lastAttempt=-120;}
                s.policyAction=Why="align immunity with delayed contact";
                return originalSide;
            }
        }
    }
}
