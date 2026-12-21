using System;
using System.IO;
using System.Collections.Generic;
using UnityEngine;
namespace SkulGym {
    public sealed partial class State {
        public int fieldPlans,fieldFrames;
        public float clearAtX,fieldCost;
    }
    // A persistent attack can outlast every available dash. Two geometric escape
    // candidates are tested against the current floor and the previous trajectory.
    internal static partial class Pilot {
        sealed class Occupancy {
            readonly Dictionary<string,float[]> models=new Dictionary<string,float[]>();
            int room,who,side,last;
            public int plans,frames;
            public void Begin(string basePath){
                models.Clear();room=-1;who=side=last=plans=frames=0;
                if(String.IsNullOrEmpty(basePath))return;
                string path=Path.Combine(Path.GetDirectoryName(basePath),"fields.json");
                if(!File.Exists(path))return;
                var file=JsonUtility.FromJson<SweepLibrary>(File.ReadAllText(path));
                if(file==null || file.keys==null||file.values.Length!=file.keys.Length*10)throw new InvalidDataException("Attack volume model");
                for(int i=0;i<file.keys.Length;i++){
                    var row=new float[10];Array.Copy(file.values,10*i,row,0,10);models.Add(file.keys[i],row);
                }
            }
            static float Cost(State s,float x,int dir,int pref){
                var pad=nav.Here(s.footX,s.footY,.46f);
                float distance=Math.Abs(x-s.footX);
                if((dir<0&&s.wallLeft)||(dir>0&&s.wallRight))distance+=25;
                if(pad!=null){
                    if(pad.Gap(x)>.05f)distance+=7+Math.Min(8,pad.Gap(x));
                    else if(pad.harm)distance+=5;
                }
                if(s.bounds!=null&&s.bounds.Length==4&&(x<s.bounds[0]+s.halfWidth||x>s.bounds[2]-s.halfWidth))distance+=24;
                if(pref!=0&&dir!=pref)distance+=2.3f;
                if(s.facing==dir)distance-=.22f;
                return distance;
            }
            public int Avoid(State s){
                if(models.Count==0||s.enemyTiming==null||s.enemyCount==0||s.cleared&&!s.combat)return -1;
                if(s.frame-last>6||s.room!=room){who=side=0;room=s.room;}
                float best=.028f;int i=-1;float[] q=null;
                for(int j=0;j<s.enemyCount;j++){
                    float kind=s.enemies[13*j+7];
                    if((kind!=2&&kind!=3)||String.IsNullOrEmpty(s.enemyMotionClips[j]))continue;
                    string key=(s.enemyBodies[j]??"").Replace("(Clone)","")+"|"+s.enemyMotionClips[j];
                    float[] a;
                    if(!models.TryGetValue(key,out a)||a[6]<=best||a[9]==0&&s.enemyTiming[3*j]>a[5]+.032f)continue;
                    float dy=s.footY-EY(s,j);
                    if(dy+s.bodyHeight<a[1]-.5f||dy>a[3]+.42f)continue;
                    i=j;q=a;best=q[6];
                }
                if(i<0)return -1;
                int id=s.enemyIds[i],m=i*3;
                bool rev=s.enemies[i*13+6]<0,warm=q[9]>0;
                float x=EX(s,i),left=x+(rev?-q[2]:q[0])-s.halfWidth-.51f,right=x+(rev?-q[0]:q[2])+s.halfWidth+.51f;
                float time=s.enemyTiming[m];
                float speed=Math.Max(1f/60,s.enemyTiming[m+2]);
                float lead=(warm?(s.enemyTiming[m+1]-time)+q[4]:q[4]-time)/speed;
                int prefer=who==id?side:0;
                float innerLeft=left,innerRight=right;
                // Replaying only the damage box ignores environmental forces.
                // Reserve enough space for the measured inward motion up to release.
                float travel=q[8]*Math.Min(150,Math.Max(0,(q[5]-(warm?0:time))/speed));
                left-=travel;right+=travel;
                float scoreLeft=Cost(s,left,-1,prefer),scoreRight=Cost(s,right,1,prefer);
                if(q[8]>0 && prefer!=0 && !warm){
                    if(prefer==1)scoreLeft+=32;else scoreRight+=32;
                }
                int d=s.footX<left?-1:s.footX>right?1:scoreLeft<scoreRight?-1:1;
                float target=d<0?left:right;
                float remaining=d*(target-s.footX);
                if(remaining< -7 && !warm)return -1;
                if(warm && lead>Math.Max(56,remaining*13+18) && travel<.1f)return -1;
                if(who!=id||s.frame-last>6)plans++;
                last=s.frame;side=d;who=id;frames++;
                s.fieldCost=q[6];s.clearAtX=target;
                int dir=d<0?L:R;
                if(travel>.15f && (d<0?s.footX<innerLeft-.3f:s.footX>innerRight+.3f) &&
                    (remaining<=.1f || (d<0?s.wallLeft:s.wallRight))){
                    Why="resist inward motion";return dir;
                }
                if(remaining<=.06f){
                    // Stay outside the box. Threats with an independent contact
                    // estimate can still prompt movement farther from the volume.
                    Why="hold outside long attack";
                    float source,eta;
                    if(Danger(s,out source,out eta)&&s.dashReady&&s.facing==d&&t-lastDodge>=9){
                        lastDodge=t;Why="protect outside field";return dir|Dash;
                    }
                    if(s.hasEssence&&!Has(s.essence,"Slime")&&s.essenceCd<=.001f&&Math.Abs(s.footX-x)<5.9f&&t-lastCall>32&&CommitEssence(s)){
                        lastCall=t;Why="summon from cover";return Ess;
                    }
                    return 0;
                }
                bool wall=d<0?s.wallLeft:s.wallRight;
                if(wall&&remaining>.35f){
                    if(s.hasEssence&&Has(s.essence,"Slime")&&s.essenceCd<.001f&&t-lastCall>24&&lead<12){
                        lastCall=t;Why="shelter from field";return Ess;
                    }
                    if(s.grounded&&t-lastJump>18&&lead<14&&!s.ceiling){lastJump=t;Why="leave field vertically";return Jump;}
                    return -1;
                }
                Why="clear long attack";
                if(s.dashReady&&!s.evasion&&!s.invulnerability&&t-lastDodge>=10&&s.facing==d&&lead<remaining*12+5 && (remaining>.35f||lead<2)){
                    lastDodge=t;Why="leave attack volume";return dir|Dash;
                }
                return dir;
            }
        }
        static readonly Occupancy fields=new Occupancy();
    }
}
