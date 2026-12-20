using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;
using System.Globalization;
namespace SkulGym {
    // Six-observation scenarios from completed development games. Rows contain
    // normalized HP losses, recoveries and an indicator of a boss fight.
    [Serializable]
    internal sealed class PressureBudget {
#pragma warning disable 0649
        public int version,count,stride;
        public float[] rows;
#pragma warning restore 0649
        public void Check(){
            if(version!=1||count<1||stride!=21||rows==null||rows.Length!=count*stride)
                throw new ArgumentException("Encounter model shape");
            for(int i=0;i<rows.Length;i++)if(float.IsNaN(rows[i])||float.IsInfinity(rows[i]))throw new ArgumentException("Encounter model value");
        }
        internal struct Effect {
            public float entry,cap,room,boss,life,lethal,finish;
            public bool Present(){return entry+room+life+lethal+finish>0;}
        }
        static readonly Regex tags=new Regex("<[^>]+>");
        static readonly Regex amounts=new Regex("[0-9]+(?:[.][0-9]+)?(?:/[0-9]+(?:[.][0-9]+)?)*");
        static float Band(MatchCollection values,int item,int level){
            if(level<1||item>=values.Count)return 0;
            string[] options=values[item].Value.Split('/');
            float x;
            if(!float.TryParse(options[Math.Min(level-1,options.Length-1)],NumberStyles.Float,CultureInfo.InvariantCulture,out x))return 0;
            return Math.Max(0,Math.Min(100,x));
        }
        public static Effect Read(string description,int tier){
            var q=new Effect();
            if(tier<=0||String.IsNullOrEmpty(description))return q;
            string s=tags.Replace(description,"").ToLowerInvariant();
            MatchCollection v=amounts.Matches(s);
            bool map=s.Contains("地图")||s.Contains("map")||s.Contains("맵");
            bool boss=s.Contains("首领")||s.Contains("boss")||s.Contains("보스");
            bool shield=s.Contains("护盾")||s.Contains("barrier")||s.Contains("shield")||s.Contains("보호막");
            bool hp=s.Contains("生命")||s.Contains("health")||s.Contains("hp")||s.Contains("체력");
            if(map && shield && (s.Contains("进入")||s.Contains("enter")||s.Contains("입장"))){
                q.entry=Band(v,0,tier);q.cap=Math.Max(q.entry,Band(v,1,tier));
            }else if(map && boss && hp && !s.Contains("%")){
                q.room=Band(v,0,tier);q.boss=Band(v,1,tier);
            }else if(hp && (s.Contains("致命")||s.Contains("fatal")||s.Contains("lethal")||s.Contains("치명적인 피해"))){
                q.lethal=Band(v,0,tier)*.01f;
            }else if(hp && boss && (s.Contains("立即")||s.Contains("instantly")||s.Contains("즉시"))){
                q.finish=Band(v,0,tier)*.01f;
            }else if(hp&&v.Count==1&&(s.Contains("生命值上限增加")||s.Contains("increases max hp")||s.Contains("최대 체력이"))){
                q.life=Band(v,0,tier)*.01f;
            }
            return q;
        }
        internal struct View {
            public int stage,difficulty;
            public float maximum,life,shield,reserve,multiplier,refund,priorRecovery;
        }
        static float Clamp(float x,float a,float b){return Math.Min(b,Math.Max(a,x));}
        float Evaluate(int from,View s,Effect option){
            float scale=1+option.life,limit=s.maximum*scale;
            float hp=s.life*scale,barrier=s.shield;
            float revive=option.lethal*limit,spare=s.reserve*limit;
            float low=hp,weight=0;
            for(int j=0;j<6;j++){
                int k=from+3+3*j;
                bool key=rows[k+2]>.5f;
                bool active=rows[k]+rows[k+1]>.001f;
                if(option.entry>0)barrier=Math.Max(barrier,Math.Min(option.cap,barrier+option.entry));
                float horizon=key?1-option.finish:1;
                float incoming=rows[k]*s.maximum*s.multiplier*horizon;
                float paid=Math.Min(barrier,incoming);barrier-=paid;
                float healing=Math.Max(0,rows[k+1]*s.maximum*horizon-paid*s.refund);
                // Mid-encounter recovery cannot be spent until a hit has been survived.
                float burst=Math.Min(incoming-paid,(key?.16f:.26f)*limit);
                hp-=burst;
                if(hp<=0 && revive>0){hp+=revive;revive=0;}
                if(hp<=0 && spare>0){hp+=spare;spare=0;}
                if(hp>0){
                    float rest=incoming-paid-burst;
                    hp-=rest-Math.Min(healing,rest+.58f*burst);
                    if(hp<=0 && revive>0){hp+=revive;revive=0;}
                    if(hp<=0 && spare>0){hp+=spare;spare=0;}
                    if(hp>0)hp=Math.Min(limit,hp+Math.Max(0,healing-rest-.58f*burst));
                }
                low=Math.Min(low,hp);
                weight+=(float)Math.Tanh(2.7f*(hp+spare+revive)/s.maximum);
                if(hp<=0)return .12f*j+.10f*weight+.15f*Clamp(hp/s.maximum,-1,0);
                if(active)hp=Math.Min(limit,hp+(key?option.boss:option.room)*s.priorRecovery);
            }
            return 1.5f+.10f*weight+.64f*(hp+spare+revive+.48f*barrier)/s.maximum+.38f*low/s.maximum;
        }
        public float Additional(View s,Effect current,Effect next){
            if(!next.Present()||s.maximum<1)return 0;
            double total=0,gain=0;
            for(int i=0;i<rows.Length;i+=stride){
                float shift=rows[i]-s.stage;
                if(shift<0)continue;
                float dm=(rows[i+1]-s.difficulty)/4.0f;
                double weight=rows[i+2]/((1+dm*dm)*(1+shift*shift));
                float delta=Evaluate(i,s,next)-Evaluate(i,s,current);
                gain+=weight*delta;total+=weight;
            }
            return total>0?Math.Max(0,(float)(gain/total)):0;
        }
    }
}
