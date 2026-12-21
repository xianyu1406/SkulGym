using System;
using System.Collections.Generic;
using UnityEngine;

namespace SkulGym {
    // Platform graph rebuilt from the current colliders. Costs and failed edges are room-local.
    internal sealed partial class Walk {
        const int L=1,R=2,D=8,J=16,B=32;
        internal sealed class Floor {
            public int id;
            public float l,r,y;
            public bool thin,pad,harm;
            public float Clamp(float x,float margin=.15f){return Math.Max(l+margin,Math.Min(r-margin,x));}
            public float Gap(float x){return Math.Max(0,Math.Max(l-x,x-r));}
            public override string ToString(){return id+"@"+y.ToString("F1");}
        }
        internal class Hop {
            public Floor a,b;
            public float from,to,seconds,exposure;
            public float predictedTravel;public int predictedAt=-1;
            public Flight flight; public int op; // 0 walk, 1 jump, 2 descend, 3 walk off
            public long Key{get{return a.id*65536L+b.id+(op==3&&to<from?4294967296L:0);}}
        }
        internal List<Floor> floors=new List<Floor>();
        List<Hop>[] edges;float[] geometry;
        internal string note="";
        Dictionary<long,float> avoid=new Dictionary<long,float>();
        int lift=-100, born,begin,lastGround,attempts,jumpAt=-200,lastDash=-200,lastDrop=-200;
        int blocked,prevDirection,lastNav=-200,edgeHold;
        int crossingAt=-500;float crossingX,crossingY;
        internal bool Crossing(State s){
            return !s.grounded&&s.frame-crossingAt>=0&&s.frame-crossingAt<76&&s.footY>crossingY-.65f;
        }
        float oldX,oldY,previousDX,previousDY;int directionChanges,steadyUntil,steady;
        Hop active;Floor launch;
        int room=-1,shapeCode;
        float[] launchers;int riding=-1,stepTime,rideStart,cooldown;
        // Scene queries do not guarantee order, so sort-free geometry fingerprints include only collision edges.
        int Fingerprint(float[] segments){
            unchecked{
                int code=segments.Length;
                for(int k=0;k<segments.Length;k+=4){
                    int v=(int)Math.Round(segments[k]*16);
                    for(int j=1;j<=3;j++)v=v*731+(int)Math.Round(segments[k+j]*16);
                    code+=v*(v+713);
                }
                return code;
            }
        }
        string map;
        // Damage on a static hazard can be attributed even if the attacking
        // object is not in the active enemy list. All learning is room-local.
        float[] lossAt=new float[0];
        float lastCapacity,lastHp;int observedAt=-10,groundHit=-200;
        int sourceAt=-1;
        int HazardIndex(float x,float y,float w,float h){
            if(spikes==null)return -1;
            for(int j=0;j+3<spikes.Length;j+=4)
                if(x+w>spikes[j] && x-w<spikes[j+2] && y+h>spikes[j+1] && y<spikes[j+3])return j;
            return -1;
        }
        public void PriceContact(State s,float hp,float maximum){
            float lost=Math.Min(maximum*.48f,lastHp-hp);
            if(observedAt+1!=s.frame || lastCapacity!=maximum)lost=0;
            observedAt=s.frame;lastHp=hp;lastCapacity=maximum;
            if(s.blocked||lost<.5f||spikes==null||spikes.Length==0)return;
            int i=HazardIndex(s.footX,s.footY-.13f,s.halfWidth+.11f,s.bodyHeight+.22f);
            if(i<0)return;
            if(lossAt.Length!=spikes.Length)lossAt=new float[spikes.Length];
            float risk=lost/Math.Max(1,hp);
            lossAt[i]=Math.Min(30,lossAt[i]+.7f+24*risk);
            sourceAt=i;groundHit=s.frame;
            if(active!=null&&active.op==1){
                float old;avoid.TryGetValue(active.Key,out old);
                avoid[active.Key]=Math.Min(76,old+1.55f+42*risk);
            }
        }
        bool OverlapsRisk(Hop h,int i){
            float l=Math.Min(h.from,h.to),r=Math.Max(h.from,h.to);
            float high=Math.Max(h.a.y,h.b.y)+(h.op==1?5.75f:1.45f);
            float low=Math.Min(h.a.y,h.b.y)-.18f;
            return l<spikes[i+2]+.37f&&r>spikes[i]-.37f&&low<spikes[i+3]&&high>spikes[i+1];
        }
        float ExposurePrice(Hop h){
            if(spikes==null||spikes.Length==0)return 0;
            float cost=0;
            if(h.op==1 && h.b.y<h.a.y-.55f){
                // A nominal descending jump under a shelf can carry the player
                // onto a different, higher floor. Preserve a low route if one exists.
                float left=Math.Min(h.to,h.from),right=Math.Max(h.to,h.from);
                foreach(var upper in floors){
                    if(upper==h.a||upper==h.b||upper.thin||upper.y<h.a.y-.54f||upper.y>h.a.y+5.12f)continue;
                    float overlap=Math.Min(upper.r,right)-Math.Max(upper.l,left);
                    if(overlap<.21f)continue;
                    cost+=upper.harm?36:24;break;
                }
            }
            // Walking off a ledge requires a free horizontal exit. A raised
            // neighbour at ankle height cannot be crossed by holding left/right.
            if(h.op==3){
                float x=h.to<h.from?h.a.l-.23f:h.a.r+.23f;
                foreach(var next in floors){
                    if(next!=h.a&&!next.thin&&next.y>h.a.y+.14f&&next.y<h.a.y+1.49f&&next.Gap(x)<.02f){
                        cost+=36;break;
                    }
                }
            }
            return cost;
        }
        float LostHere(Hop h){
            if(sourceAt<0||spikes==null||spikes.Length!=lossAt.Length)return 0;
            float amount=0;
            for(int i=0;i<lossAt.Length;i+=4)
                if(lossAt[i]>0 && (h.a.y>spikes[i+1]-.35f || h.op==1) && OverlapsRisk(h,i))
                    amount=Math.Max(amount,lossAt[i]);
            return amount;
        }
        public int SafeLanding(State s,float targetX){
            if(sourceAt<0||spikes==null||sourceAt+3>=spikes.Length||s.frame-groundHit>44||s.frame-groundHit<1||
                !s.grounded||s.ceiling||s.frame-jumpAt<13||s.blocked)return -1;
            if(HazardIndex(s.footX,s.footY,s.halfWidth,s.bodyHeight)<0)return -1;
            var floor=Here(s.footX,s.footY,.29f);
            if(floor==null||edges==null)return -1;
            float best=999,landing=0;
            foreach(var dest in floors){
                float rise=dest.y-s.footY;
                if(dest.pad||rise>2.1f||rise< -1.55f)continue;
                foreach(int sign in new[]{-1,1}){
                    float x=dest.Clamp((sign<0?spikes[sourceAt]:spikes[sourceAt+2])+sign*(s.halfWidth+.38f),s.halfWidth+.09f);
                    float span=Math.Abs(x-s.footX);
                    if((x-s.footX)*sign<=.15f||span>4.86f||dest.Gap(x)>.05f)continue;
                    if(HazardIndex(x,dest.y,s.halfWidth+.13f,s.bodyHeight)>=0)continue;
                    float cost=span+.15f*Math.Abs(targetX-x)+Math.Max(0,rise)*.38f;
                    if(span>3.1f)cost+=s.dashReady?1:9;
                    if(cost<best){best=cost;landing=x;}
                }
            }
            if(best>9)return -1;
            Forget();crossingX=landing;crossingY=s.footY;crossingAt=s.frame;
            return Dir(landing-s.footX)|Jump(s.frame);
        }


        internal static TransitModel forecast;
        State actor;float walkSpeed=5;int revision;float heightScore,widthScore;string categoryScore;
        // Expected elapsed time including ordinary misses and recovery attempts.
        // The damage head was weaker on validation and is never used for routing.
        float LearnedTravel(Hop candidate){
            if(forecast==null||!search||actor==null||actor.bodyHeight<.15f)return 0;
            if(candidate.predictedAt==revision)return candidate.predictedTravel;
            float miss,unused,delay;
            float[] routeInput=Arc(actor,candidate,walkSpeed);long stamp=DecisionStudy.Enter();
            Components.placement++;forecast.Predict(routeInput,out miss,out unused,out delay);DecisionStudy.Exit(4,stamp);
            float estimate=delay*2.75f;
            float retry=Math.Min(2.4f,miss/Math.Max(.25f,1-miss));
            candidate.predictedTravel=.47f*estimate*(1+retry);
            DecisionStudy.Edge(miss,unused,delay,candidate.predictedTravel);candidate.predictedAt=revision;
            return candidate.predictedTravel;
        }
        public void Refresh(State s){
            actor=s;
            if(s.frame==0 || s.room!=room)walkSpeed=5;
            if(s.grounded&&Math.Abs(s.vx)>3.6f&&Math.Abs(s.vx)<8.05f)
                walkSpeed=.94f*walkSpeed+.06f*Math.Abs(s.vx);
            if(Math.Abs(s.bodyHeight-heightScore)>.18f||Math.Abs(s.halfWidth-widthScore)>.12f||categoryScore!=s.category){
                heightScore=s.bodyHeight;widthScore=s.halfWidth;categoryScore=s.category;revision++;
            }
            if(room!=s.room || map!=s.map || s.frame==0){
                room=s.room;map=s.map;sourceAt=-1;observedAt=-10;groundHit=-200;lossAt=new float[0];spikes=null;
                floors.Clear();avoid.Clear();badFlights.Clear();launchFrame=-1000;launchIndex=-1;repeatFailures=0;active=null;edges=null;launch=null;lift=-100;
                launchers=null;riding=-1;stepTime=rideStart=cooldown=-100;
                born=lastGround=begin=s.frame;attempts=0;blocked=0;steadyUntil=directionChanges=steady=0;
                jumpAt=lastDrop=lastDash=lastNav=-200;crossingAt=-500;
            }
            if(s.segments!=null&&s.segments.Length>0){
                if(s.launchers!=null && s.launchers.Length>0){
                    if(riding>=0 && launchers!=null && launchers.Length>riding+1){
                        float nearest=2;int slot=-1;
                        for(int i=0;i<s.launchers.Length;i+=3){
                            float distance=Math.Abs(s.launchers[i]-launchers[riding])+Math.Abs(s.launchers[i+1]-launchers[riding+1]);
                            if(distance<nearest){nearest=distance;slot=i;}
                        }
                        riding=slot;
                    }
                    launchers=s.launchers;
                }
                int nextCode=Fingerprint(s.segments);
                bool drift=shapeCode!=nextCode;
                if(floors.Count==0 || !s.blocked && (drift || s.grounded && s.frame-born>200 && Here(s.footX,s.footY,.28f)==null)){
                    if(drift)avoid.Clear();
                    Build(s);shapeCode=nextCode;born=s.frame;
                }
            }
            if(s.grounded)lastGround=s.frame;
            if(s.vy>18 && s.frame-lift>24){
                Floor pad=Here(s.footX,s.footY-.34f,1.25f);
                if(pad==null || !pad.pad)foreach(var f in floors)if(f.pad&&f.Gap(s.footX)<.58f&&Math.Abs(f.y-s.footY)<2.9f){pad=f;break;}
                if(pad!=null&&pad.pad){
                    if(active!=null && active.op==4 && active.a==pad && s.frame-begin>20)Miss(active);
                    launch=pad;lift=s.frame;
                }
            }
        }
        void Build(State s){
            floors.Clear();active=null;edges=null;
            if(s.bounds==null||s.bounds.Length!=4)return;
            CacheObstacles(s);var a=geometry=s.segments;
            for(int i=0;i+3<a.Length;i+=4){
                if(a[i+3]!=1 && a[i+3]!=2)continue;
                float l=a[i],r=a[i+1],y=a[i+2]+.027f;
                if(l>s.bounds[2]+1||r<s.bounds[0]-1||y<s.bounds[1]-.5f||y>s.bounds[3]+20||r-l<.32f)continue;
                if(y<=s.bounds[1]+.15f && l<s.bounds[0]-.5f && r>s.bounds[2]+.5f)continue;
                // Dead undersides often accompany a solid's exposed top.
                bool covered=false;
                if(a[i+3]==1)for(int j=0;j+3<a.Length;j+=4){
                    if(a[j+3]!=1||a[j+2]<y+.12f||a[j+2]>y+1.06f)continue;
                    if(a[j]<=l+.06f&&a[j+1]>=r-.06f){covered=true;break;}
                }
                if(covered)continue;
                bool soft=a[i+3]==2;
                for(int j=floors.Count-1;j>=0;j--){
                    Floor f=floors[j];
                    if(f.thin==soft && Math.Abs(f.y-y)<.102f && f.r>=l-.13f && f.l<=r+.13f){
                        l=Math.Min(l,f.l);r=Math.Max(r,f.r);y=Math.Max(y,f.y);soft=soft&&f.thin;
                        floors.RemoveAt(j);
                    }
                }
                floors.Add(new Floor{l=l,r=r,y=y,thin=soft});
            }
            SegmentObstacles();
            floors.Sort((a1,b1)=>a1.y==b1.y?a1.l.CompareTo(b1.l):a1.y.CompareTo(b1.y));
            if(s.springs!=null)for(int i=0;i+2<s.springs.Length;i+=3){
                var f=Here(s.springs[i],s.springs[i+1],.26f);
                if(f!=null)f.pad=true;
            }
            if(s.spikes!=null)for(int i=0;i<s.spikes.Length;i+=4){
                var f=Here((s.spikes[i]+s.spikes[i+2])*.5f,s.spikes[i+1],1.6f);
                if(f!=null)f.harm=true;
            }
            if(floors.Count>200)floors.RemoveRange(200,floors.Count-200);
            edges=new List<Hop>[floors.Count];
            for(int i=0;i<floors.Count;i++){floors[i].id=i;edges[i]=new List<Hop>();}
            foreach(Floor f in floors)foreach(Floor g in floors)if(f!=g)Connect(f,g);
            foreach(var list in edges)foreach(var step in list)step.exposure=ExposurePrice(step);
        }
        bool Sealed(float x,float y,float high){
            foreach(var v in blocks){
                if(v[3]==3&&Math.Abs(v[2]-x)<.045f && v[0]<=y+.19f && v[1]>=high-.08f)return true;
            }
            return false;
        }
        void SegmentObstacles(){
            // A single floor polygon may extend underneath separate solid blocks.
            // Split it into traversable intervals before computing exits and take-off points.
            var stack=floors.ToArray();
            foreach(var cap in stack){
                if(cap.thin||cap.r-cap.l<.32f)continue;
                for(int j=floors.Count-1;j>=0;j--){
                    Floor f=floors[j];
                    if(f==cap||cap.l<f.l+.16f||cap.r>f.r-.16f||cap.y<=f.y+.5f||cap.y>f.y+7.1f)continue;
                    if(!Sealed(cap.l,f.y,cap.y)||!Sealed(cap.r,f.y,cap.y))continue;
                    floors.RemoveAt(j);
                    if(cap.l-f.l>.29f)floors.Add(new Floor{l=f.l,r=cap.l,y=f.y,thin=f.thin});
                    if(f.r-cap.r>.29f)floors.Add(new Floor{l=cap.r,r=f.r,y=f.y,thin=f.thin});
                }
            }
        }
        bool CanEnter(float x,Floor g){
            float end=g.Clamp(x,.24f);
            if(g.Gap(x)<.07f)return true;
            for(int i=0;i<geometry.Length;i+=4){
                if(geometry[i+3]!=3)continue;
                float wall=geometry[i+2];
                if(wall<=Math.Min(x,end)+.02f||wall>=Math.Max(x,end)-.02f)continue;
                if(geometry[i]<g.y+.15f && geometry[i+1]>g.y+2.1f)return false;
            }
            return true;
        }
        bool Headroom(float x,float y,float clearance){
            foreach(var wall in blocks){
                if(wall[3]!=-1 || x<=wall[0]+.018f || x>=wall[1]-.018f)continue;
                if(wall[2]>y+.025f&&wall[2]<y+clearance)return false;
            }
            return true;
        }
        bool ClearDrop(Floor f,Floor g,float x){
            if(!CanEnter(x,g))return false;
            if(!Headroom(f.Clamp(x,.12f),f.y,.56f))return false;
            foreach(Floor h in floors){
                if(h==f||h==g||h.y>=f.y-.11f||h.y<=g.y+.11f)continue;
                if(h.Gap(x)<.02f&&!h.thin)return false;
            }
            return true;
        }
        void Connect(Floor f,Floor g,int edgeSide=0){
            float dy=g.y-f.y;
            if(f.pad&&dy>1.6f&&dy<11.2f){
                var start=(f.l+f.r)*.5f;
                // Bouncing under a solid shelf cannot reach the shelf by
                // going through its underside. Look for a lateral landing.
                if(!g.thin && g.l<=start+.16f && g.r>=start-.16f)return;
                float dest=g.pad?(g.l+g.r)*.5f:g.Clamp(start,.23f);
                if(Math.Abs(dest-start)<7.7f && CanEnter(start,g))
                    edges[f.id].Add(new Hop{a=f,b=g,from=start,to=dest,op=4,seconds=.5f+.1f*Math.Abs(dest-start)});
                return;
            }
            if(dy>4.76f)return;
            float gap=Math.Max(0,Math.Max(f.l-g.r,g.l-f.r));
            if(gap>9.0f || dy>3.8f && gap>6.4f)return;
            float x=0,z=0,penalty=0;
            int op=0;
            float lo=Math.Max(f.l,g.l),hi=Math.Min(f.r,g.r);
            if(dy< -1 && !f.thin && g.l>=f.l && g.r<=f.r && Math.Min(g.l-f.l,f.r-g.r)>2)return;
            if(dy<-.12f && hi>lo+.23f && f.thin){
                op=2;
                x=z=(lo+hi)*.5f;
                if(!ClearDrop(f,g,x))return;
            }else if(dy<-.12f && gap<1.42f){
                float left=f.l-.76f,right=f.r+.76f;
                float a=ClearDrop(f,g,left)?g.Gap(left):100,b=ClearDrop(f,g,right)?g.Gap(right):100;
                float feasible=dy< -4.5f?4.28f:1.8f;
                if(Math.Min(a,b)>feasible)return;
                // A single lower floor can have two very different access paths.
                // Keep both until the player's position and destination are known.
                if(edgeSide==0 && Math.Max(a,b)<=feasible && f.r-f.l>1.55f){
                    Connect(f,g,-1);Connect(f,g,1);return;
                }
                if(edgeSide<0)b=100;
                if(edgeSide>0)a=100;
                x=a<b?f.l+.11f:f.r-.11f;
                z=a<b?left:right;op=3;
                if(g.pad)penalty+=6f;
                penalty+=Math.Min(a,b)*.17f;
            }else if(Math.Abs(dy)<=.12f&&gap<.28f){
                op=0;x=f.Clamp((g.l+g.r)*.5f);z=g.Clamp(x,.32f);
            }else{
                op=1;
                if(dy>.11f && !g.thin && g.l<=f.l-.14f && g.r>=f.r+.14f)return;
                if(hi>lo+.21f && g.thin){
                    x=z=(lo+hi)*.5f;
                }else{
                    bool right=g.l+g.r>f.l+f.r;
                    if(dy>0&&!g.thin){
                        if(g.l<=f.l+.11f)right=false;
                        else if(g.r>=f.r-.11f)right=true;
                        else if(hi>lo)right=g.l-f.l>f.r-g.r;
                    }
                    x=f.Clamp(right?g.l-.72f:g.r+.72f,.22f);
                    z=g.Clamp(right?g.l+.61f:g.r-.61f,.26f);
                }
                if(gap>5.1f)penalty+=3.8f+Math.Max(0,gap-5.5f)*2.1f;
                if(gap>3.8f&&dy>1.8f)penalty+=1f;
                if(dy>4.48f)penalty+=1.9f;
                foreach(var h in floors){
                    if(h==f||h==g||h.thin||h.y<=f.y+.15f)continue;
                    if(h.y<=f.y+Math.Max(dy+.35f,1.6f) && h.l<x && h.r>x)return;
                    if(h.y<=f.y+Math.Max(dy+2f,2.25f) && h.Gap((x+z)*.5f)<.05f)penalty+=3;
                }
            }
            if(op==1 && dy<-.5f && !Headroom(x,f.y,.56f))return;
            if(op==1 && dy<-.5f && !ClearDrop(f,g,z))penalty+=39f;
            // Identify jumps that would need to travel beneath a low soffit, but
            // could only reach the far edge with a rising or airborne dash.
            if(op==1 && gap>1.4f && dy>=-.2f){
                foreach(var ceiling in blocks){
                    if(ceiling[3]!=-1||ceiling[2]<=f.y+.1f||ceiling[2]>f.y+1.93f)continue;
                    // Only the open gap counts. The underside of the destination and
                    // colliders embedded in it are not obstacles in the approach corridor.
                    float start=Math.Min(f.r,g.r),stop=Math.Max(f.l,g.l);
                    if(Math.Min(ceiling[1],stop)-Math.Max(ceiling[0],start)>.27f){penalty+=21;break;}
                }
            }
            if(op==1 && gap>1.55f && Math.Abs(dy)<.65f && !f.thin && !g.thin){
                // A direct jump cannot pass through an overhang lower than both platforms.
                // Any viable crossing must first visit the floor beneath the lintel.
                foreach(var wall in blocks){
                    if(wall[3]!=-1 || wall[2]<Math.Min(f.y,g.y)-.04f || wall[2]>Math.Min(f.y,g.y)+.83f)continue;
                    if(Math.Min(wall[1],Math.Max(x,z))-Math.Max(wall[0],Math.Min(x,z))>.35f)return;
                }
            }
            if(op!=2 && Math.Abs(x-z)>.04f){
                for(int j=0;j<geometry.Length;j+=4){
                    if(geometry[j+3]!=3)continue;
                    float wall=geometry[j+2];
                    if(wall<Math.Min(x,z)-.09f||wall>Math.Max(x,z)+.09f)continue;
                    float bottom=geometry[j],top=geometry[j+1];
                    if(bottom<=f.y+.24f && top>=f.y+1.6f && top<f.y+4.79f){
                        // Platforms may use a separate thin cap collider on top of a wall.
                        for(int k=0;k<geometry.Length;k+=4)
                            if(geometry[k+3]==3 && Math.Abs(wall-geometry[k+2])<.045f && geometry[k]<=top+.035f && geometry[k+1]>top)
                                top=geometry[k+1];
                    }
                    if(bottom<=f.y+.24f && top>=f.y+4.79f)return;
                    if(bottom<=f.y+.1f && top>f.y+.45f){
                        for(int k=0;k<geometry.Length;k+=4){
                            if(geometry[k+3]!=-1 || Math.Abs(top-geometry[k+2])>.07f)continue;
                            if(x<wall&&Math.Abs(geometry[k+1]-wall)<.12f&&geometry[k]<wall-.25f)return;
                            if(x>wall&&Math.Abs(geometry[k]-wall)<.12f&&geometry[k+1]>wall+.25f)return;
                        }
                    }
                    if(dy<0 && bottom<=g.y+.42f&&top>=f.y+3.0f)return;
                    if(bottom<=f.y+.08f && top>f.y+.42f && dy<-.2f && Math.Abs(wall-x)<1.1f)return;
                    if(dy>0 && bottom<g.y-1.1f && top>g.y+.31f && Math.Abs(wall-z)<1f)return;
                }
            }
            edges[f.id].Add(new Hop{a=f,b=g,from=x,to=z,op=op,seconds=penalty+Math.Abs(x-z)*.13f+(op==1?(dy>2.27f?.91f:.59f):.32f)+Math.Max(0,-dy)*.035f});
        }
        internal Floor Here(float x,float y,float height=.32f){
            float best=float.MaxValue;Floor ans=null;
            foreach(var f in floors){
                float gap=f.Gap(x);
                if(gap>.62f||Math.Abs(y-f.y)>height)continue;
                float v=gap+Math.Abs(y-f.y)*2;
                if(v<best){ans=f;best=v;}
            }
            return ans;
        }
        internal bool SupportsDrop(float x,float y,State s){
            if(floors.Count==0||s.bounds==null||s.bounds.Length!=4)return true;
            if(y<s.bounds[1]+.24f||x<s.bounds[0]-.5f||x>s.bounds[2]+.5f)return false;
            foreach(var f in floors)if(f.y>s.bounds[1]+.2f && f.y<=y+.42f && f.Gap(x)<.75f)return true;
            return false;
        }
        internal Floor Target(float x,float y){
            float best=float.MaxValue;Floor ans=null;
            foreach(var f in floors){
                float v=1.28f*f.Gap(x)+Math.Abs(y-f.y)+(f.y>y+.82f?1.65f:0);
                if(v<best){ans=f;best=v;}
            }
            return best>12?null:ans;
        }
        Hop Next(Floor a,Floor goal,float x,float gx,bool frontier=false){
            Hop selected=SolveQuery(a,goal,x,gx,frontier,true);
            if(a!=null&&goal!=null&&a!=goal&&actor!=null&&forecast!=null&&DecisionStudy.ReadPath(actor.frame)){
                // Read-only graph comparison. No live phase, failed edge or cached
                // prediction is consumed by the no-cost pass.
                Hop alternative=SolveQuery(a,goal,x,gx,frontier,false);
                DecisionStudy.PathChoice(a.id,goal.id,alternative==null?-1:alternative.b.id,selected==null?-1:selected.b.id);
            }
            return selected;
        }
        Hop SolveQuery(Floor a,Floor goal,float x,float gx,bool frontier,bool useLearned){
            if(a==null || goal==null || goal==a || edges==null)return null;
            var n=floors.Count;var dist=new float[n];var pos=new float[n];
            var first=new Hop[n];var done=new bool[n];
            for(int i=0;i<n;i++)dist[i]=float.MaxValue;
            dist[a.id]=0;pos[a.id]=x;
            for(int i=0;i<n;i++){
                int k=-1;float best=float.MaxValue;
                for(int j=0;j<n;j++)if(!done[j]&&dist[j]<best){best=dist[j];k=j;}
                if(k==-1)break;
                if(k==goal.id)return first[k];
                done[k]=true;
                foreach(var edge in edges[k]){
                    int j=edge.b.id;
                    if(done[j])continue;
                    float extra=0;avoid.TryGetValue(edge.Key,out extra);
                    float cost=best+(edge.b.harm?15:0)+edge.seconds+Math.Abs(pos[k]-edge.from)*.19f+extra;
                    cost+=edge.exposure+LostHere(edge)+(useLearned?LearnedTravel(edge):0);
                    if(edge.b.pad && edge.b.y<edge.a.y-.4f && goal.y>=edge.a.y-.45f)cost+=7;
                    if(goal.y<a.y-.45f && edge.b.y>goal.y+.75f){
                        bool bounce=edge.b.pad;
                        if(!bounce)foreach(var pad in floors){
                            if(pad.pad && Math.Abs(pad.y-edge.b.y)<.88f && pad.Gap(edge.to)<.52f){bounce=true;break;}
                        }
                        if(bounce)cost+=25;
                    }
                    if(j==goal.id)cost+=Math.Abs(gx-edge.to)*.19f;
                    if(cost<dist[j]){
                        dist[j]=cost;pos[j]=edge.to;first[j]=first[k]??edge;
                    }
                }
            }
            if(frontier){
                // The last section of a room may only be built after visiting the
                // intermediate floor. Route toward the nearest reachable frontier.
                int nearest=a.id;
                float gap=goal.Gap(x)+Math.Abs(goal.y-a.y)*2.55f;
                for(int j=0;j<n;j++){
                    if(!done[j]||first[j]==null||floors[j].pad)continue;
                    float remaining=floors[j].Gap(gx)+Math.Abs(goal.y-floors[j].y)*2.55f;
                    float value=remaining+.08f*dist[j];
                    if(value<gap-.2f){gap=value;nearest=j;}
                }
                return first[nearest];
            }
            return null;
        }
        static int Dir(float d,float threshold=.065f){return d>threshold?R:d< -threshold?L:0;}
        static float Clamp(float x,float low,float hi){return Math.Max(low,Math.Min(hi,x));}
        void Miss(Hop h){
            if(h==null)return;
            float cost;avoid.TryGetValue(h.Key,out cost);avoid[h.Key]=Math.Min(64,cost+3.75f);
            Diagnose(h);
            attempts++;
            active=null;
        }
        int LowPass(State s,Floor floor,Hop target){
            float x=s.footX,y=s.footY,end=target.from;
            if(Math.Abs(x-end)<.38f||target.b.y-y>2.45f)return 0;
            if(end<x?s.wallLeft:s.wallRight)return 0;
            if(!Headroom(end,y,s.bodyHeight-.03f))return 0;
            foreach(var face in blocks){
                if(face[3]!=3||face[0]>y+s.bodyHeight-.055f||face[1]<y+.08f)continue;
                if(face[2]>Math.Min(x,end)+.025f&&face[2]<Math.Max(x,end)-.025f)return 0;
            }
            foreach(var box in blocks){
                if(box[3]!=-1 || box[2]<y+s.bodyHeight-.04f || box[2]>y+s.bodyHeight+1.65f)continue;
                float l=Math.Max(floor.l,box[0]),r=Math.Min(floor.r,box[1]);
                if(r-l<.3f||x<end && (l>end-.18f||r<x-s.halfWidth-.15f) || x>end && (r<end+.18f||l>x+s.halfWidth+.15f))continue;
                int dir=end>x?R:L;
                if(s.dashReady && s.frame-lastDash>21 && Math.Abs(x-end)>2.38f && (s.facing>0)==(dir==R) &&
                    (x<end?l-x:x-r)<.42f){lastDash=s.frame;return dir|B;}
                return dir;
            }
            return 0;
        }
        public bool InFlight(State s){
            return active!=null && s.frame-begin<120 && !s.grounded &&
                (active.op==1 && (Math.Abs(active.to-active.from)>2.3f || active.b.y>active.a.y+1.35f) || active.op==3);
        }
        public bool ProtectLanding(State s,float x,float y){
            if(active==null||active.b==null||s.grounded||s.frame-begin>110)return false;
            if(active.op!=1&&active.op!=4)return false;
            var dst=active.b;
            if(dst.y<=active.a.y+1 || Math.Abs(y-dst.y)>1.45f || dst.Gap(x)>1.5f)return false;
            // A downward aerial attack can cancel the second jump. Wait until
            // the planned landing is underfoot before spending that input.
            return s.footY<dst.y+.18f || dst.Gap(s.footX)>.08f;
        }
        public float NextDirection(State s,float x,float y){
            if(active!=null && active.b!=null&&s.frame-begin<120&&!s.grounded)return active.to-s.footX;
            var a=Here(s.footX,s.footY,.44f);var b=Target(x,y);
            if(a==null||b==null||a==b)return x-s.footX;
            var h=Next(a,b,s.footX,x);
            if(h==null)return x-s.footX;
            return Math.Abs(h.from-s.footX)>.33f?h.from-s.footX:h.to-s.footX;
        }
        public bool SpringRoute(State s){
            if(active!=null&&(active.op==4 || active.b.pad))return true;
            foreach(var f in floors)if(f.pad && f.Gap(s.footX)<.9f && Math.Abs(s.footY-f.y)<2.1f)return true;
            return s.vy>18;
        }
        public void Forget(){active=null;begin=-1;blocked=0;}
        int Jump(int t){jumpAt=t;return J;}
        int Transport(State s,ref float gx,ref float gy){
            if(launchers==null||launchers.Length<3||s.frame<cooldown)return -1;
            float x=s.footX,y=s.footY;
            if(riding>=launchers.Length)riding=-1;
            if(riding>=0){
                if(s.frame-rideStart>850 || s.frame-stepTime>94 && stepTime>0){
                    cooldown=s.frame+245;riding=-1;stepTime=-1;Forget();return -1;
                }
                if(stepTime>0 && (Math.Abs(x-launchers[riding])>5||Math.Abs(y-launchers[riding+1])>4)){
                    riding=-1;stepTime=-1;cooldown=s.frame+95;Forget();return -1;
                }
            }
            if(riding<0 && s.grounded){
                Floor src=Here(x,y),dst=Target(gx,gy);
                if(src==null||dst==src||dst!=null&&Next(src,dst,x,gx)!=null)return -1;
                if(Math.Abs(x-gx)<8f && gy-y<4.75f)return -1;
                float best=float.MaxValue;
                for(int i=0;i+2<launchers.Length;i+=3){
                    Floor pad=Here(launchers[i],launchers[i+1],.24f);
                    if(pad==null||pad!=src&&Next(src,pad,x,launchers[i])==null)continue;
                    float score=Math.Abs(x-launchers[i])+Math.Abs(y-launchers[i+1])*1.4f;
                    if(score<best){best=score;riding=i;}
                }
                if(riding>=0){stepTime=-1;rideStart=s.frame;Forget();}
            }
            if(riding<0)return -1;
            gx=launchers[riding];gy=launchers[riding+1];
            if(stepTime>0||Math.Abs(x-gx)<.5f*launchers[riding+2]+.14f && s.grounded && Math.Abs(y-gy)<.25f){
                if(stepTime<0)stepTime=s.frame;
                note="ride transport";return 0;
            }
            return -1;
        }
        public int Go(State s,float gx,float gy,bool precise=false){
            int ride=Transport(s,ref gx,ref gy);if(ride>=0)return ride;
            if(s.frame<steadyUntil && s.frame-lastNav<3 && Math.Abs(s.footY-previousDY)<.26f &&
                Math.Abs(s.footX-previousDX)<.75f && !s.ceiling && Math.Abs(s.vy)<2.1f){
                lastNav=s.frame;note="stabilize footing";return steady;
            }
            int last=lastNav,old=steady;
            int mv=Control(s,gx,gy,precise);
            steady=mv;
            if((mv==L&&old==R||mv==R&&old==L) && s.frame-last==1 && Math.Abs(s.footX-previousDX)<.2f && Math.Abs(s.footY-previousDY)<.05f && Math.Abs(s.vy)<1.1f){
                if(++directionChanges>=5){
                    var floor=Here(s.footX,s.footY,.2f);
                    if(floor!=null){
                        int step=Dir(floor.Clamp(s.footX,.32f)-s.footX,.02f);
                        if(step!=0)steady=step;
                    }
                    steadyUntil=s.frame+8;directionChanges=0;active=null;
                    note="stabilize footing";mv=steady;
                }
            }else directionChanges=0;
            previousDX=s.footX;previousDY=s.footY;
            return mv;
        }
        int Control(State s,float gx,float gy,bool precise){
            int t=s.frame;
            float x=s.footX,y=s.footY,dx=gx-x,dy=gy-y;
            int towards=Dir(dx,precise?.08f:.15f);
            if(lastNav<t-12){Forget();}
            if(t-lastNav<4 && Math.Abs(oldX-x)<.007f&&Math.Abs(oldY-y)<.007f&&prevDirection!=0)blocked++;
            else blocked=0;
            lastNav=t;oldX=x;oldY=y;prevDirection=towards;
            if(blocked>=17){Miss(active);blocked=0;edgeHold=t+10;}
            if(t<edgeHold&&s.grounded &&(s.wallLeft||s.wallRight))return s.wallLeft?R:L;
            Floor cur=Here(x,y),dest=Target(gx,gy);
            // The landing frame still carries the previous downward velocity.
            bool grounded=s.grounded;
            if(Crossing(s)){
                // Keep the take-off point as the immediate objective while airborne.
                float remain=crossingX-x;
                int dir=Dir(remain,.095f);
                note="cross exposed floor";
                if(Math.Abs(remain)>3.85f && s.facing==(remain>0?1:-1) &&
                    s.dashReady&&t-lastDash>20&&y>crossingY+.85f&&t-crossingAt>6){
                    lastDash=t;return dir|B;
                }
                return dir;
            }
            if(grounded)crossingAt=-500;
            if(launch!=null && t-lift<9 && dest!=null && launch.id<floors.Count && dest.y>launch.y+1){
                var lifted=Next(launch,dest,x,gx);
                if(lifted!=null && lifted.op==4){
                    active=lifted;begin=t;launch=null;grounded=false;
                }
            }
            if(!grounded && active!=null && active.op==1 && active.b.thin && !active.b.pad && y>active.b.y+.28f && s.vy<1.35f && active.b.Gap(x)<.32f && active.b!=dest){
                var next=Next(active.b,dest,x,gx);
                if(next!=null && next.op==1 && Math.Abs(next.from-x)<1.26f && next.b.y>active.b.y){
                    note="land "+active.b;
                    return Dir(next.from-x,.075f);
                }
            }
            if(grounded && cur!=null && cur.pad && dest!=null && cur!=dest && dest.y>cur.y+1 && (active==null||active.op!=4)){
                var padHop=Next(cur,dest,x,gx);
                if(padHop!=null&&padHop.op==4){active=padHop;begin=t;}
            }
            if(grounded&&cur!=null&&cur.harm&&dest!=null&&dest!=cur&&s.frame-jumpAt>9){
                Hop h=Next(cur,dest,x,gx);
                if(h!=null && h.op==1){
                    int duck=LowPass(s,cur,h);
                    if(duck!=0){active=null;note="cross low passage";return duck;}
                    float climb=h.b.y-cur.y;
                    // A solid lip above this landing prevents rising in place.
                    // On a harmful floor clear the vertical corridor first,
                    // without walking all the way to a nominal take-off point.
                    if(!h.b.thin&&climb>.18f&&climb<4.79f){
                        int outside=h.from<h.b.l? -1:h.from>h.b.r?1:0;
                        float rim=outside<0?h.b.l:h.b.r;
                        float launchX=rim+outside*(s.halfWidth+.15f);
                        if(outside!=0 && (x-rim)*outside<s.halfWidth+.105f && cur.Gap(launchX)<.025f&&
                           (outside<0?!s.wallLeft:!s.wallRight)){
                            active=null;note="clear overhead edge";
                            return outside<0?L:R;
                        }
                    }
                    float margin=Math.Max(2.45f,6.05f-Math.Max(0,climb-2.2f)*1.57f);
                    if(h.b.Gap(x)>margin && cur.Gap(h.from)<.12f && Math.Abs(h.from-x)>.3f && !(s.wallLeft&&h.from<x || s.wallRight&&h.from>x)){
                        active=null;note="move to launch";
                        float side=h.from>x?1:-1;
                        crossingX=cur.Clamp((side>0?h.b.l:h.b.r)-side*(margin-.2f),.35f);
                        if(!s.ceiling&&side*(crossingX-x)>.7f&&t-jumpAt>10){
                            crossingY=cur.y;crossingAt=t;
                            note="hop over hazard";return Dir(crossingX-x)|Jump(t);
                        }
                        return Dir(h.from-x);
                    }
                    active=new Hop{a=h.a,b=h.b,from=x,to=h.to,op=1};begin=t;
                    active.flight=ChooseFlight(s,active);
                    if(!active.flight.selected && search && Math.Abs(h.from-x)>.26f && h.a.Gap(h.from)<.1f &&
                        (h.b.y>cur.y+2.5f || h.b.Gap(x)>3.3f) && !(s.wallLeft&&h.from<x||s.wallRight&&h.from>x)){
                        active=null;note="seek viable takeoff";
                        return Dir(h.from-x);
                    }
                    note="escape thorns";
                    int heading=Dir(active.to-x);
                    if(active.flight.selected)return PredictMove(s,active,0,heading);
                    return heading|Jump(t);
                }
            }
            if(grounded){
                if(active!=null&&t-begin>5){
                    if(cur==active.b){if(active.flight.selected)touchdowns++;avoid.Remove(active.Key);badFlights.Remove(active.Key);active=null;attempts=0;}
                    else if(cur!=active.a || t-begin>90 || (t-begin>14 && active.op==1))Miss(active);
                }
                if(active==null && cur!=null&&dest!=null&&cur!=dest){
                    var h=Next(cur,dest,x,gx,true);
                    if(h!=null){
                        float from=h.from,to=h.to;
                        float lo=Math.Max(h.a.l,h.b.l)+.25f,hi=Math.Min(h.a.r,h.b.r)-.25f;
                        if(hi>lo&&((h.op==1&&h.b.thin)||h.op==2)){
                            float safety=Math.Min(Math.Max(.1f,(hi-lo)*.49f),s.halfWidth+.13f);
                            from=to=Clamp(x,lo+safety,hi-safety);
                        }
                        if(h.b.pad)to=(h.b.l+h.b.r)*.5f;
                        else if(h.op==1 && h.b.thin && hi>lo && hi-lo<1.8f)from=to=(lo+hi)*.5f;
                        if(h.op==1&&attempts>0&&h.a.r-h.a.l>1.25f&&(!h.b.thin||hi<lo)){
                            from=h.a.Clamp(from+((attempts%3)-1)*.38f,.14f);
                        }
                        note="approach "+h.a+">"+h.b;
                        if(h.op==1 && !h.b.thin && h.b.y>h.a.y+.35f){
                            float clearance=Math.Max(.57f,s.halfWidth+.24f);
                            if(to>from)from=h.a.Clamp(Math.Min(from,h.b.l-clearance),.14f);
                            else from=h.a.Clamp(Math.Max(from,h.b.r+clearance),.14f);
                        }
                        from=Takeoff(s,h,from,to);
                        if(Math.Abs(from-x)>(h.op==3?.2f:h.op==1&&(!h.b.thin||badFlights.ContainsKey(h.Key))?.075f:.2f) && !(cur.Gap(x)>.025f && ((x<cur.l&&to<x)||(x>cur.r&&to>x))) && !((from>x&&s.wallRight)||(from<x&&s.wallLeft)))return Dir(from-x);
                        active=new Hop{a=h.a,b=h.b,from=from,to=to,op=h.op};
                        active.flight=ChooseFlight(s,active);
                        begin=t;
                    }
                }
            }
            if(active!=null && t-begin<132+Math.Max(0,active.a.y-active.b.y)*3){
                Hop h=active;
                int dt=t-begin;
                float remain=h.to-x;
                int k=Dir(remain,.08f);
                note="edge "+h.op+" "+h.a+">"+h.b;
                if(h.op==4){
                    if(s.grounded && cur==h.a)return Dir(h.from-x);
                    if(y<h.b.y+.02f && !h.b.thin && s.vy>2f){
                        float center=(h.a.l+h.a.r)*.5f;
                        if(center>h.b.r)return Dir(Math.Max(center,h.b.r+s.halfWidth+.12f)-x);
                        if(center<h.b.l)return Dir(Math.Min(center,h.b.l-s.halfWidth-.12f)-x);
                    }
                    if(!grounded&&s.vy<1.2f && y<h.b.y+.45f && s.airJumpCount==0 && dt>10 && t-jumpAt>14 && !s.ceiling)return k|Jump(t);
                    if(s.vy<2&&Math.Abs(remain)>2.8f&&y>h.b.y&&s.dashReady&&t-lastDash>22){lastDash=t;return k|B;}
                    return k;
                }
                if(h.op==3){
                    if(grounded && cur==h.a)k=h.to<h.from?L:R;
                    else if(y<h.a.y-s.bodyHeight-.93f){
                        float aim=h.b.Clamp(gx,.32f),gap=h.b.Gap(x);
                        k=Dir(aim-x);
                        if(!grounded && gap>s.halfWidth+.22f && y>h.b.y+.2f && s.vy< -1 && dt>6){
                            float available=(float)((s.vy+Math.Sqrt(s.vy*s.vy+80*(y-h.b.y)))/40);
                            if(gap>s.halfWidth+4.75f*available-.11f){
                                if(k!=0 && s.dashReady && t-lastDash>16 && s.facing==(k==R?1:-1) && Math.Abs(aim-x)>1.8f){
                                    lastDash=t;note="return under ledge";return k|B;
                                }
                                if(gap>1.05f && h.a.y-y>s.bodyHeight+2.1f && s.airJumpCount==0 && t-jumpAt>20 && t-lastDash>16){
                                    note="save descent";return k|Jump(t);
                                }
                            }
                        }
                    }
                    else if(h.a.Gap(x)<s.halfWidth+.1f)k=h.to<h.from?L:R;
                }
                if(h.op==2){
                    if(grounded &&dt%14==0 && t-lastDrop>=10){lastDrop=t;return D|Jump(t);}
                    if(dt<=5)return D;
                }
                if(h.op==1){
                    if(h.flight.selected && dt<=h.flight.land+12)return PredictMove(s,h,dt,k);
                    if(h.b.pad)k=Dir((h.b.l+h.b.r)*.5f-x,.06f);
                    if(!h.b.thin && h.b.y>h.a.y+.2f && y<h.b.y+.04f && h.b.Gap(x)<s.halfWidth+.26f && h.b.Gap(x)>.01f)k=0;
                    if(dt==0 || (grounded && dt<=5 && t-jumpAt>2))return k|Jump(t);
                    float rise=h.b.y-h.a.y;
                    bool twice=rise>1.72f || Math.Abs(h.to-h.from)>2.56f || h.b.Gap(x)>.48f && y<h.b.y+.31f;
                    if(twice && !grounded && s.airJumpCount==0 && s.vy> -8 && dt>=(rise>=4.2f?20:19) && t-jumpAt>=8 && !s.ceiling)return k|Jump(t);
                    if(!grounded&&s.vy<=2&&s.vy>-8&&s.airJumpCount>0&&Math.Abs(remain)>2.13f&&h.b.Gap(x)>1.60f&&k!=0&&s.dashReady&&t-lastDash>20&&y>h.b.y-.1f&&s.facing==(remain>0?1:-1)){
                        lastDash=t;return k|B;
                    }
                }
                if(h.op==0&&dt>12)active=null;
                return k;
            }
            if(active!=null)Miss(active);
            note=cur==null?"free":"floor "+cur;
            if(grounded){
                if(dy< -1.1f&&(cur==null ||cur.thin)&&t-lastDrop>17 && (Math.Abs(dx)<2.8f||cur!=null&&cur.thin&&(s.wallRight||s.wallLeft))){lastDrop=t;return D|Jump(t);}
                bool wall=(s.wallLeft&&towards==L)||(s.wallRight&&towards==R);
                if((wall||dy>1.13f&&Math.Abs(dx)<3.4f)&&t-jumpAt>7){
                    return towards|Jump(t);
                }
            }else if(t-lastGround>12 && t-jumpAt>=17 && s.airJumpCount==0 && dy>.08f && s.vy<1.2f && !s.ceiling){
                return towards|Jump(t);
            }
            return towards;
        }
    }
}
