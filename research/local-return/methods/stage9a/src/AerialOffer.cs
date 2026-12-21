using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace SkulGym {
    internal sealed partial class Walk {
        // Determine the free vertical corridor at a prospective takeoff. Stop at the
        // first solid ceiling. A one-way platform imposes no upward constraint.
        public bool CredibleConnection(State s,Floor here,float x,float y){
            var goal=Here(x,y,.54f);
            if(goal==null||here==null||goal==here)return false;
            var first=Next(here,goal,s.footX,x);
            if(first==null)return false;
            float missed;
            if(avoid.TryGetValue(first.Key,out missed)&&missed>11)return false;
            return first.seconds+first.exposure<14;
        }
        public float ApexLimit(float x,float y,float w,float h){
            float height=4.76f;
            foreach(var wall in blocks){
                if(wall[3]!=-1||wall[2]<y+.05f||x+w<=wall[0]+.005f||x-w>=wall[1]-.005f)continue;
                height=Math.Min(height,wall[2]-y-h-.04f);
            }
            return Math.Max(0,height);
        }
        public bool ClearAscent(float x,float y,float w,float h,float rise){
            if(spikes==null)return true;
            for(int n=0;n+3<spikes.Length;n+=4){
                if(x+w<=spikes[n]||x-w>=spikes[n+2]||y>spikes[n+3]||y+h+rise<spikes[n+1])continue;
                return false;
            }
            return true;
        }
    }
    [Serializable]
    internal class StrikeDistribution {
#pragma warning disable 0649
        public int version,width;
        public string[] names;
        public float[] values;
#pragma warning restore 0649
        public void Check(){
            if(version!=1||width!=144||names==null||names.Length<1||values.Length!=names.Length*width)
                throw new InvalidDataException("Contact table dimensions");
            foreach(float x in values)if(!(x>=0&&x<=1))throw new InvalidDataException("Contact table range");
        }
        public int TypeIndex(string name){
            if(String.IsNullOrEmpty(name))return 0;
            if(name.Length>2&&name[name.Length-2]=='_'&&Char.IsDigit(name[name.Length-1]))name=name.Substring(0,name.Length-2);
            return Math.Max(0,Array.IndexOf(names,name));
        }
        public float Score(int who,int action,float across,float rise){
            int ix=Math.Min(3,Math.Max(0,(int)(across/1.25f)));
            int iy=Math.Min(5,Math.Max(0,(int)(rise+1)));
            return values[who*width+action*24+4*iy+ix];
        }
    }
    public sealed partial class State {
        public int reachProbes,reachHits;
    }
    internal static partial class Pilot {
        sealed class AerialSearch {
            StrikeDistribution dist;
            int room=-1,enemy,phase,began,choice,issued,until,airSince,proposals,success;
            int[] keys={Attack,SkillA,SkillB,Swap,Ess};
            readonly Dictionary<long,int> tried=new Dictionary<long,int>();
            float takeoff,best,origin,startingLife,maxRise;
            long planKey;string head;
            struct OptionFeedback {
                internal int failed,standDown;
                internal float targetY;
            }
            readonly Dictionary<int,OptionFeedback> attempts=new Dictionary<int,OptionFeedback>();
            OptionFeedback current;
            internal bool HasMovement(int who,float height){
                if(!attempts.TryGetValue(who,out current)||Math.Abs(height-current.targetY)>1.6f){
                    current=new OptionFeedback{targetY=height};
                }
                return current.standDown<=t;
            }
            public void Report(State s){s.reachProbes=proposals;s.reachHits=success;}
            public void Init(){
                dist=null;room=-1;proposals=success=phase=0;tried.Clear();
                string path=DecisionStudy.classical?null:Environment.GetEnvironmentVariable("PILOT_REACH");
                if(String.IsNullOrEmpty(path))return;
                dist=JsonUtility.FromJson<StrikeDistribution>(File.ReadAllText(path));dist.Check();
            }
            bool Ready(State s,int index){
                return index==0||index==1&&s.skill1Ready||index==2&&s.skill2Ready||
                     index==3&&s.swapReady&&!String.IsNullOrEmpty(s.nextSkull)||
                     index==4&&s.hasEssence&&s.essenceCd<=.001f&&CommitEssence(s);
            }
            void Plan(State s,int actor,Walk.Floor supported,float x,float y,float width){
                float feet=s.footY,w=s.halfWidth,h=s.bodyHeight;
                best=-10;choice=-1;
                int profile=dist.TypeIndex(s.skull);
                // Sample takeoffs in egocentric coordinates; only distinct approach
                // corridors that admit the player's current body shape are considered.
                for(int j=-18;j<=18;j++){
                    float u=supported.Clamp(x+j*.245f,w+.11f);
                    if(supported.Gap(u)>.01f || Math.Abs(u-s.footX)>8.5f)continue;
                    float rise=nav.ApexLimit(u,feet,w+.085f,h);
                    if(rise<.68f)continue;
                    float gap=Math.Max(0,Math.Abs(u-x)-width-w),vertical=y-feet-rise-h;
                    float missDistance=(float)Math.Sqrt(gap*gap+Math.Max(0,vertical)*Math.Max(0,vertical));
                    if(vertical>3.5f||gap>5.1f||!nav.ClearAscent(u,feet,w,h,rise))continue;
                    for(int a=0;a<keys.Length;a++){
                        if(!Ready(s,a))continue;
                        int bin=(int)Math.Round((u-x)*1.35f);
                        long index=(((long)profile*8+a)*2+(bin<0?0:1))*16+Math.Min(15,Math.Abs(bin));
                        int count;tried.TryGetValue(index,out count);
                        float contact=dist.Score(profile,a,gap,vertical);
                        float geometry=1f/(1+.28f*gap+.63f*Math.Max(0,vertical)+missDistance*missDistance*.75f);
                        float value=(.19f+contact)*geometry/(1+count*1.6f)-.005f*Math.Abs(u-s.footX);
                        if(value<=best)continue;
                        best=value;choice=a;planKey=index;takeoff=u;maxRise=rise;
                    }
                }
                if(choice<0)return;
                enemy=s.enemyIds[actor];head=s.skull;phase=1;began=t;airSince=-1;issued=-1;
                origin=feet;startingLife=s.enemies[13*actor+4];nav.Forget();
            }
            void Done(bool hit){
                if(hit){success++;tried.Clear();until=t+42;attempts.Remove(enemy);}
                else{
                    int count;tried.TryGetValue(planKey,out count);tried[planKey]=count+1;
                    // After a dry action window discount this option, giving
                    // movement and other targets time to establish an alternative.
                    current.failed++;
                    current.standDown=t+Math.Min(1300,12*current.failed*current.failed);
                    attempts[enemy]=current;
                    until=t+6;
                }
                phase=0;
            }
            public int Move(State s,int actor){
                if(dist==null||actor<0)return -1;
                if(room!=s.room){room=s.room;phase=0;until=-1;tried.Clear();attempts.Clear();enemy=0;}
                if(phase!=0&&enemy!=s.enemyIds[actor]){phase=0;until=t+9;}
                if(s.blocked||s.dialogue||s.hp<=0||t<until)return -1;
                if(phase!=0&&s.enemies[13*actor+4]<startingLife-.01f){Done(true);return -1;}
                if(phase==0 && (!s.grounded||t-idle<210||s.evasion||s.invulnerability))return -1;
                float x=BodyX(s,actor),y=BodyY(s,actor),width=s.enemies[13*actor+8]*.5f;
                if(phase==0){
                    var island=nav.Here(s.footX,s.footY,.26f);
                    float up=y-s.footY;
                    if(island==null||island.harm||island.pad||island.Gap(x)>3.85f||up<2.35f||up>8.6f)return -1;
                    if(nav.CredibleConnection(s,island,x,y))return -1;
                    if(!HasMovement(s.enemyIds[actor],y-island.y))return -1;
                    if(enemy!=s.enemyIds[actor])tried.Clear();
                    Plan(s,actor,island,x,y,width);
                    if(phase==0){until=t+25;return -1;}
                }
                if(t-began>290 || s.footY<origin-1.5f || s.skull!=head&&choice!=3){Done(false);return -1;}
                float source,eta;if(Danger(s,out source,out eta)&&!s.evasion&&s.dashReady){Done(false);return -1;}
                float delta=takeoff-s.footX;
                if(phase==1){
                    if(!s.grounded){Done(false);return -1;}
                    if(Math.Abs(delta)>.097f){Why="line up open column";return Dir(delta,.07f);}
                    if((priorKey&Jump)!=0||t-lastJump<5){Why="ready aerial";return 0;}
                    phase=2;airSince=lastJump=t;Why="probe vertical reach";return Jump;
                }
                if(s.grounded&&t-airSince>7){Done(false);return -1;}
                int side=Dir(x-s.footX,.12f);
                float remaining=y-s.footY-s.bodyHeight;
                bool second=maxRise>2.52f && y-origin>s.bodyHeight+2.1f;
                if(phase==2&&second&&t-airSince>12&&s.airJumpCount==0&&s.vy<3.1f&&!s.ceiling&&t-lastJump>7){
                    lastJump=t;Why="extend ascent";return Jump;
                }
                int mask=keys[choice];
                if(phase==2&&(!second||s.airJumpCount>0||s.ceiling||t-airSince>35)&&s.vy<3.2f&&t-airSince>7){
                    if(side!=0 && side!=(s.facing>0?R:L)&&s.vy>-.75f){Why="turn above ledge";return side;}
                    if(!Ready(s,choice)){Done(false);return -1;}
                    issued=t;proposals++;phase=3;Why=s.policyAction="sample vertical contact";
                    if(mask==Swap)lastSwap=t;else if(mask==Ess)lastCall=t;else if(mask==Attack)lastSwing=t;else lastCast=t;
                    return side|mask;
                }
                if(phase==3){
                    Why="check contact";
                    if(t-issued>46){Done(false);return -1;}
                    return remaining<1.75f?side:0;
                }
                Why="control ascent";return 0;
            }
        }
        static readonly AerialSearch verticalRange=new AerialSearch();
    }
}
