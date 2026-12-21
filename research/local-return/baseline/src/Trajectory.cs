using System;
using System.Collections.Generic;

namespace SkulGym {
    // Small shooting planner. Score landing margin, time and hazard exposure across two speed perturbations.
    // A losing proposal cannot directly suppress a reactive recovery.
    internal sealed partial class Walk {
        internal struct Flight {
            internal int second,boost,delay,land;
            internal float value,origin;
            internal bool selected;
        }
        internal static bool search=Environment.GetEnvironmentVariable("PILOT_MOTION")!="graph";
        internal int proposals,plans,touchdowns;
        List<float[]> blocks=new List<float[]>();float[] spikes;
        static readonly int[] doubleTimes={-1,19,23,28,14,32,36};
        static readonly int[] boostTimes={-1,35,43,24};
        static readonly int[] starts={0,8,14,21};
        void CacheObstacles(State s){
            spikes=s.spikes;
            blocks.Clear();
            var v=s.segments;
            for(int i=0;i<v.Length;i+=4){
                float a=v[i],b=v[i+1],c=v[i+2];
                if(v[i+3]==3||v[i+3]==-1)blocks.Add(new[]{a,b,c,v[i+3]});
            }
        }
        // The same command sequence can miss repeatedly despite a valid nominal
        // route. Store failures by directed platform edge within the current room.
        // Keep independent memory for earlier landings on the way back to the edge.
        readonly Dictionary<long,List<Flight>> badFlights=new Dictionary<long,List<Flight>>();
        int repeatFailures;
        public int FailedFlights(){return repeatFailures;}
        void Diagnose(Hop edge){
            if(edge==null||edge.op!=1||!edge.flight.selected||lastNav-begin<8)return;
            List<Flight> prior;
            if(!badFlights.TryGetValue(edge.Key,out prior))badFlights[edge.Key]=prior=new List<Flight>();
            if(prior.Count>0)repeatFailures++;
            if(prior.Count>=9)prior.RemoveAt(0);
            prior.Add(edge.flight);
        }
        static float Novelty(List<Flight> prior,Flight candidate){
            if(prior==null)return 0;
            float cost=0;
            foreach(var miss in prior){
                int dt=Math.Abs(miss.second-candidate.second);
                float weight=(dt==0?1f:dt<=3?.38f:.045f);
                if(miss.delay!=candidate.delay)weight*=.4f;
                if(miss.boost!=candidate.boost)weight*=.72f;
                float shifted=Math.Min(1,Math.Abs(miss.origin-candidate.origin)/.77f);
                cost+=31f*weight*(1-.88f*shifted);
            }
            return Math.Min(150,cost);
        }
        long launchKey;int launchIndex=-1,launchFrame=-1;float launchSite,launchScale;
        static readonly float[] changes={0,-.32f,.32f,-.71f,.71f,-1.26f,1.26f};
        // Compare reachable launch positions when the same route fails in play.
        // Use the observed body dimensions, not a map-specific marker.
        float Takeoff(State s,Hop edge,float from,float to){
            List<Flight> attempts;
            if(!search||edge.op!=1||edge.a.pad||edge.a.harm||!s.grounded||!badFlights.TryGetValue(edge.Key,out attempts)||attempts.Count==0)return from;
            if(launchKey==edge.Key&&launchIndex==attempts.Count&&Math.Abs(launchScale-s.bodyHeight)<.04f&&s.frame>=launchFrame&&s.frame-launchFrame<170)return launchSite;
            float best=-1000,proposed=from;
            List<float> tested=new List<float>();
            foreach(float v in changes){
                float position=edge.a.Clamp(from+v,.095f);
                bool fresh=true;
                foreach(float q in tested)if(Math.Abs(q-position)<.055f)fresh=false;
                if(!fresh)continue;
                tested.Add(position);
                var hop=new Hop{a=edge.a,b=edge.b,from=position,to=to,op=1};
                Flight estimate=RollChoices(s,hop,position);
                if(!estimate.selected)continue;
                float merit=estimate.value-1.20f*Math.Abs(s.footX-position);
                if(merit>best){best=merit;proposed=position;}
            }
            launchKey=edge.Key;launchIndex=attempts.Count;launchFrame=s.frame;launchScale=s.bodyHeight;
            launchSite=proposed;return proposed;
        }
        Flight ChooseFlight(State s,Hop route){return RollChoices(s,route,s.footX);}
        Flight RollChoices(State s,Hop route,float origin){
            Flight best=new Flight{value=-999,selected=false};
            if(!search||route.op!=1||route.a.pad||!s.grounded)return best;
            float delta=route.b.y-route.a.y,span=Math.Abs(route.to-origin);
            float speed=Math.Max(.078f,Math.Min(.115f,Math.Abs(s.vx)/60));
            if(speed<.080f)speed=5f/60;
            List<Flight> prior;
            badFlights.TryGetValue(route.Key,out prior);
            foreach(int second in doubleTimes){
                if(second==-1&&delta>2.39f)continue;
                foreach(int boost in boostTimes){
                    if(boost!=-1&&(!s.dashReady ||span<3.45f || second<0&&boost>=34 || second>boost-4))continue;
                    foreach(int delay in starts){
                        if(delay>0 && (route.b.thin||delta<.25f))continue;
                        if(delay>0&&span>4.1f)continue;
                        var q=new Flight{second=second,boost=boost,delay=delay,origin=origin};
                        float mid=Roll(s,route,speed,ref q);
                        if(mid<0)continue;
                        Flight lo=q,hi=q;
                        float slow=Roll(s,route,speed*.952f,ref lo);
                        float fast=Roll(s,route,speed*1.05f,ref hi);
                        float v=mid*.56f+slow*.22f+fast*.22f-Novelty(prior,q);
                        if(v<=best.value)continue;
                        q.selected=true;q.value=v;best=q;
                    }
                }
            }
            if(best.selected)plans++;
            return best;
        }
        static bool VerticalClearance(Hop route,float start,float y,float width){
            if(!route.a.harm || route.b.thin || route.b.y<=route.a.y+.18f || y>=route.b.y+.02f)return false;
            float offset=route.b.Gap(start)-width;
            return offset>=.025f && offset<=.68f;
        }
        float Roll(State s,Hop h,float speed,ref Flight q){
            proposals++;
            float x=q.origin,y=s.footY,vy=0,width=Math.Max(.22f,s.halfWidth),height=Math.Max(.6f,s.bodyHeight);
            int face=s.facing,boost=0,dashSide=0;
            float hazard=0;
            int limit=h.b.y>=h.a.y-1.5f?91:108;
            for(int tick=0;tick<limit;tick++){
                int way=tick<q.delay?0:Math.Abs(h.to-x)<.067f?0:h.to<x?-1:1;
                if(VerticalClearance(h,q.origin,y,width))way=0;
                if(tick==0||tick==q.second){vy=14.1421f;boost=0;}
                if(tick==q.boost && way!=0 && face==way){boost=14;dashSide=face;}
                float move=way*speed;
                if(way!=0)face=way;
                if(boost>0){move=dashSide*(.09f+.0145f*boost);vy=0;boost--;}
                float nx=x+move;
                vy=Math.Max(-25,vy-2f/3);float ny=y+vy/60f;
                foreach(var b in blocks){
                    float left=b[0],right=b[1],cut=b[2];
                    if(b[3]==3){
                        if(y>=right-.01f||y+height<=left+.01f)continue;
                        if(nx>x&&x+width<=cut+.055f&&nx+width>cut)nx=cut-width-.01f;
                        if(nx<x&&x-width>=cut-.055f&&nx-width<cut)nx=cut+width+.01f;
                    }else if(vy>0&&nx+width>left+.02f&&nx-width<right-.02f&&y+height<=cut+.015f&&ny+height>=cut){
                        ny=cut-height-.03f;vy=0;
                    }
                }
                if(spikes!=null)for(int j=0;j<spikes.Length;j+=4){
                    if(nx+width>spikes[j]&&nx-width<spikes[j+2]&&ny+height>spikes[j+1]&&ny<spikes[j+3])hazard+=3;
                }
                if(vy<=0){
                    Floor land=null;
                    foreach(var f in floors){
                        if(f.y>y+.018f||f.y<ny-.005f||f.Gap(nx)>width-.04f)continue;
                        if(land==null||f.y>land.y)land=f;
                    }
                    if(land!=null){
                        if(land!=h.b)return -18;
                        q.land=tick;
                        float margin=Math.Min(nx-h.b.l,h.b.r-nx);
                        float value=78+Math.Min(.68f,margin)*11-tick*.22f-Math.Abs(nx-h.to)*2f-hazard;
                        if(q.boost>=0)value-=5;
                        if(q.second>=0)value-=2;
                        return value;
                    }
                }
                x=nx;y=ny;
                if(y<h.b.y-.42f&&vy<0&&tick>q.second)return -18;
            }
            return -18;
        }
        int PredictMove(State s,Hop h,int dt,int k){
            Flight z=h.flight;
            if(dt<z.delay||VerticalClearance(h,z.origin,s.footY,s.halfWidth))k=0;
            note="roll "+h.a+">"+h.b+" j"+z.second+" d"+z.boost;
            if(dt==0||s.grounded&&dt<5&&s.frame-jumpAt>2)return k|Jump(s.frame);
            if(z.second>=0&&dt>=z.second&&dt<z.second+5&&s.airJumpCount==0&&!s.ceiling&&!s.grounded&&s.frame-jumpAt>=6)
                return k|Jump(s.frame);
            // Use the observed vertical speed after a bump or a heavy landing to detect undershoot.
            // Solve y + vt - gt²/2 = target height, including discrete-gravity correction.
            float height=s.footY-h.b.y;
            float gap=h.b.Gap(s.footX);
            if(!s.grounded && height>=.05f && s.vy<2.4f && gap>s.halfWidth+.13f && k!=0 && s.dashReady && s.frame-lastDash>20 && s.facing==(k==R?1:-1)){
                float v=s.vy-.333333f;
                float remaining=(float)((v+Math.Sqrt(v*v+80*height))/40);
                float speed=Math.Max(4.1f,Math.Min(7f,Math.Abs(s.vx)));
                float deficit=gap-s.halfWidth+.12f-remaining*speed;
                float travel=s.category=="Power"?3.35f:2.45f;
                if(deficit>.05f && deficit<travel+.22f && gap+Math.Max(.4f,h.b.r-h.b.l)>travel-.28f && (s.airJumpCount>0||z.second<0||dt>z.second+4)){
                    lastDash=s.frame;note="correct undershoot";return k|B;
                }
            }
            if(z.boost>=0&&dt==z.boost&&s.dashReady&&k!=0&&s.facing==(k==R?1:-1)){
                lastDash=s.frame;
                return k|B;
            }
            if((z.second<0||dt>z.second+5)&&s.vy< -7&&s.airJumpCount==0&&h.b.Gap(s.footX)>.6f&&s.footY<h.b.y+.66f&&!s.grounded&&s.frame-jumpAt>12)return k|Jump(s.frame);
            return k;
        }
    }
}
