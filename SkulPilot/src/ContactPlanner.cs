using System;
using System.Collections.Generic;
using B=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;

namespace SkulGym {
    // Rolling sequences of control primitives on measured surfaces. A graph
    // edge proposes a contact. A simulated first landing decides feasibility.
    internal sealed partial class ContactPlanner {
        internal struct Link {
            internal int source,target,op,index;
            internal float origin,goal,price;
            internal Link(int a,int b,int kind,float x,float u,float cost,int id){
                source=a;target=b;op=kind;origin=x;goal=u;price=cost;index=id;
            }
        }
        internal struct Move {
            internal Link edge;
            internal int second,boost,delay,frames;
            internal float departure,aim,arrival,cost,lane;
            internal bool valid;
        }
        internal struct Plan {
            internal Move first;
            internal float cost;
            internal int depth;
            internal bool complete,boundary;
        }
        readonly MotionWorld scene;
        readonly ReachEvidence history;
        internal readonly HandoffFeedback handoff=new HandoffFeedback();
        internal int Rerouted {get;private set;}
        internal int Trained {get{return history.Recorded;}}
        internal int Deferred {get{return history.Current;}}
        internal int Excluded {get;private set;}
        internal float Upper {get;private set;}
        internal void ChangeActor(){history.Clear();handoff.Clear();Release();}
        readonly Link[][] graph;
        readonly float[] offsets=new float[7];
        static readonly int[] repeats={-1,15,21,25,30};
        static readonly int[] shifts={0,10,18,26,34};
        int remainingBudget;
        internal int steps,shots,extensions,rejected,ceilings;
        internal bool Limited {get{return remainingBudget<=0;}}
        internal ContactPlanner(MotionWorld world,Link[][] routes){
            scene=world;graph=routes;history=new ReachEvidence(routes);
            if(world.decks.Length!=graph.Length)throw new ArgumentException("graph size");
            begin=new int[graph.Length+1];firstIn=new int[graph.Length];prefix=new bool[graph.Length];
        }
        // These copies are scoped to an immediate, synchronous comparison
        // inside a single decision. Neither can control the actor. Terrain and
        // this tick's edge quotes are immutable until all three solves return.
        internal ContactPlanner Fork(bool keep){
            return WithGraph(keep,graph);
        }
        ContactPlanner WithGraph(bool keep,Link[][] input){
            var other=new ContactPlanner(scene,input);
            history.CopyInto(other.history);
            if(keep)handoff.CopyAppliedInto(other.handoff);
            other.lastFloor=lastFloor;other.priorGoal=priorGoal;other.priorX=priorX;
            Array.Copy(prefix,other.prefix,prefix.Length);
            return other;
        }
        static float Abs(float x){return Math.Abs(x);}
        static float Clip(float x,float a,float b){return Math.Max(a,Math.Min(b,x));}
        static int Direction(float dx,float band){return dx>band?2:dx< -band?1:0;}
        internal static int Keys(B b,Move m,int t,D d){
            int op=m.edge.op;
            int k=Direction(m.aim-b.x,.54f*(b.floor>=0?d.walk:d.air));
            if(op==3 && b.floor==m.edge.source)k=m.edge.goal<m.edge.origin?1:2;
            if(op==2&&t<4)k=MotionFeedback.Down;
            if(op==1 && t<m.delay)k=0;
            if(op==4 && t<m.delay)k=Direction(m.lane-b.x,d.air*.54f);
            if(t==0 && (op==1||op==2))k|=MotionFeedback.Jump;
            if(t==m.second&&b.floor<0&&b.airLeft>0&&b.dashLeft==0)k|=MotionFeedback.Jump;
            if(t==m.boost&&b.canDash&&(k&3)!=0&&MotionFeedback.Sign(k)==b.facing)k|=MotionFeedback.Dash;
            return k;
        }
        // A soft risk term can influence path choice without modifying
        // the contact model. All costs and the search budget are in ticks.
        bool Fly(B b,D d,ref Move m,int age,float scale,out B land){
            shots++;land=b;int src=m.edge.source,dst=m.edge.target;
            bool left=b.floor!=src;float hazard=0;int clips=0;
            int max=age+Math.Min(136,90+(int)(Math.Max(0,b.y-scene.decks[dst].y)*2.6f));
            for(int t=age;t<max;t++){
                if(remainingBudget<=0)return false;
                remainingBudget--;steps++;
                int key=Keys(b,m,t,d);
                scene.Step(ref b,d,key,scale);
                if(b.ceiling){ceilings++;clips++;}
                if(b.wall)hazard+=.3f;
                if(scene.Exposed(b))hazard+=2.6f;
                if(b.floor!=src)left=true;
                // A first contact with an intermediate platform cannot
                // count as a completed transition through that platform.
                if(b.floor>=0&&left){
                    if(b.floor!=dst||b.dashLeft>0)return false;
                    float margin=scene.decks[dst].Margin(b.x);
                    if(margin<-.01f)return false;
                    m.frames=t+1;m.arrival=b.x;m.valid=true;land=b;
                    m.cost=t+1-age+hazard+clips*6+Max0(b.width+.12f-margin)*16+
                        Abs(m.aim-b.x)*2+(m.boost>=age?8:0)+(m.second>=age?2:0);
                    return true;
                }
                if(t-age>15&&!left&&m.edge.op!=0)return false;
                if(b.vy<=0&&b.y<scene.decks[dst].y-.35f&&m.second<=t&&
                   (left||m.edge.op==1))return false;
            }
            return false;
        }
        static float Max0(float x){return Math.Max(0,x);}
        // Generate approaches from reach geometry, including the present
        // position in an overlap and space away from a solid lip.
        int Starts(B b,Link h,float preferred){
            var src=scene.decks[h.source];var dst=scene.decks[h.target];int n=0;
            if(h.op==0||h.op==3){offsets[n++]=h.origin;return n;}
            float left=Math.Max(src.l,dst.l),right=Math.Min(src.r,dst.r);
            if((h.op==2||dst.thin)&&right-left>.18f){
                float inset=Math.Min(b.width+.075f,(right-left)*.45f);
                offsets[n++]=Clip(b.x,left+inset,right-inset);
                offsets[n++]=Clip(preferred,left+inset,right-inset);
            }
            offsets[n++]=h.origin;
            float direction=h.goal<h.origin?-1:1;
            if(h.op==1){
                offsets[n++]=src.Center(b.x,.15f);
                offsets[n++]=src.Center(h.origin-direction*(b.width+.45f),.16f);
                if(!dst.thin)offsets[n++]=src.Center(h.origin-1.65f*direction,.16f);
            }
            return n;
        }
        internal bool TryCross(B b,Link h,float after,D d,int breadth,out Move move,out B landing){
            move=new Move();landing=b;
            if(h.op<0||h.op>3||scene.decks[h.source].pad)return false;
            var dst=scene.decks[h.target];float dy=dst.y-b.y;
            int count=Starts(b,h,after);float best=float.PositiveInfinity;
            float stride=Math.Max(.04f,d.walk);
            int perEdge=Math.Min(remainingBudget,breadth>1?3800:1550);
            int cutoff=remainingBudget-perEdge;
            for(int i=0;i<count && remainingBudget>cutoff;i++){
                float origin=offsets[i];bool seen=false;
                for(int v=0;v<i;v++)if(Abs(offsets[v]-origin)<stride*.7f)seen=true;
                if(seen||!scene.CanWalk(h.source,b.x,origin,b.width,b.height))continue;
                float approach=Abs(b.x-origin)/stride;
                float aim=dst.Center(h.goal,Math.Max(.23f,b.width+.07f));
                if(h.op==2||h.op==1&&dst.thin&&dst.Gap(origin)<.1f)
                    aim=dst.Center(origin,b.width+.1f);
                if(dst.pad)aim=(dst.l+dst.r)*.5f;
                if(approach+.75f*Abs(aim-origin)/stride>best+12)continue;
                B start=b;start.x=origin;start.y=scene.decks[h.source].y;start.vy=0;
                if(approach>1)start.facing=origin>b.x?1:-1;
                bool high=h.op==1&&dy>2.32f,lip=h.op==1&&!dst.thin&&dy>.1f;
                int end=h.op!=1?1:(breadth>1?repeats.Length:3);
                for(int u=high?1:0;u<end && remainingBudget>cutoff;u++){
                    if(repeats[u]>0&&dy>4.45f&&repeats[u]<17)continue;
                    int countDelay=lip?(breadth>1?shifts.Length:3):1;
                    for(int j=0;j<countDelay && remainingBudget>cutoff;j++){
                        bool far=Abs(origin-aim)>d.air*40;
                        int options=h.op==1&&far&&b.canDash&&d.observedDash>0?2:1;
                        for(int z=0;z<options&&remainingBudget>cutoff;z++){
                            var m=new Move{edge=h,departure=origin,aim=aim,second=repeats[u],delay=shifts[j],
                                boost=z==0?-1:Math.Max(shifts[j]+2,repeats[u]<0?14:repeats[u]+7)};
                            B land;
                            if(!Fly(start,d,ref m,0,1,out land))continue;
                            // Distinguish landing locations even on the same deck.
                            m.cost+=approach;
                            float rank=m.cost+.32f*Abs(land.x-after)/stride;
                            if(rank<best){best=rank;move=m;landing=land;}
                            if(h.op==1&&u==0&&j==0&&rank<44)break;
                        }
                        if(move.valid&&j>0&&shifts[j]>move.delay+7)break;
                    }
                    if(move.valid&&u>=1&&move.second<0)break;
                }
            }
            if(!move.valid){rejected++;return false;}
            if(breadth>1&&remainingBudget>220){
                B start=b,temp;start.x=move.departure;
                var a=move;var c=move;
                if(!Fly(start,d,ref a,0,.965f,out temp))move.cost+=21;
                if(!Fly(start,d,ref c,0,1.035f,out temp))move.cost+=21;
            }
            return true;
        }
        float BaseTime(Link h){
            float rise=scene.decks[h.target].y-scene.decks[h.source].y;
            return h.price+(h.op==1?(rise>2.34f?50:34):h.op==0?6:22);
        }
        // The state in this reverse shortest path is an arrival through a
        // particular directed edge. Merging two arrivals on the same platform
        // would lose the walking distance to the next takeoff.
        readonly int[] begin,firstIn;
        int[] inNext,successor,heap,slot;
        float[] value;
        bool[] closed,invalid;
        Link[] option;
        int edgeCount,queued;
        int priorGoal=-1,lastFloor=-1;
        float priorX;
        readonly bool[] prefix;
        internal int LastSearches {get;private set;}
        internal int LastDenied {get;private set;}
        internal void Release(){
            lastFloor=priorGoal=-1;
            Array.Clear(prefix,0,prefix.Length);
        }
        void Prepare(int start,int goal,float gx){
            if(priorGoal!=goal||Math.Abs(priorX-gx)>.65f){
                Release();priorGoal=goal;priorX=gx;
            }
            if(lastFloor>=0&&lastFloor!=start)prefix[lastFloor]=true;
            lastFloor=start;prefix[start]=false;
            int n=0;
            for(int j=0;j<graph.Length;j++){firstIn[j]=-1;begin[j]=n;n+=graph[j].Length;}
            begin[graph.Length]=n;edgeCount=n;
            if(option==null||n>option.Length){
                option=new Link[n];closed=new bool[n];invalid=new bool[n];
                value=new float[n];inNext=new int[n];successor=new int[n];
                heap=new int[n];slot=new int[n];
            }
            for(int j=0;j<graph.Length;j++){
                for(int k=0;k<graph[j].Length;k++){
                    Link h=graph[j][k];int at=begin[j]+k;
                    option[at]=h;inNext[at]=firstIn[h.target];firstIn[h.target]=at;
                    // A motion may belong to a different controller. Its
                    // continuation still contributes to global reachability.
                    invalid[at]=h.op<0||h.source==h.target;
                }
            }
        }
        void Cheaper(int id,float cost,int next){
            if(closed[id]||value[id]<=cost)return;
            value[id]=cost;successor[id]=next;
            int at=slot[id];if(at<0)at=queued++;
            while(at>0){
                int parent=(at-1)/2,q=heap[parent];
                if(value[q]<=cost)break;
                heap[at]=q;slot[q]=at;at=parent;
            }
            heap[at]=id;slot[id]=at;
        }
        int Pop(){
            int result=heap[0],v=heap[--queued];closed[result]=true;slot[result]=-1;
            if(queued>0){
                int at=0;
                while(at*2+1<queued){
                    int smaller=at*2+1;
                    if(smaller+1<queued&&value[heap[smaller+1]]<value[heap[smaller]])smaller++;
                    int q=heap[smaller];if(value[q]>=value[v])break;
                    slot[q]=at;heap[at]=q;at=smaller;
                }
                heap[at]=v;slot[v]=at;
            }
            return result;
        }
        int Route(B b,int goal,float gx,float speed,bool consistent,bool reopen=false){
            LastSearches++;queued=0;
            for(int j=0;j<edgeCount;j++){
                var h=option[j];
                bool rejected=!reopen&&h.op==4&&history.Unlikely(h.source,j-begin[h.source]);
                if(!reopen&&handoff.Changes>0&&handoff.Redirected(h.source,h.target,goal)){
                    rejected=true;Rerouted++;
                }
                if(rejected)Excluded++;
                closed[j]=invalid[j]||h.target==b.floor||consistent&&prefix[h.target]||rejected;
                slot[j]=-1;successor[j]=-1;value[j]=float.PositiveInfinity;
                if(h.target==goal)Cheaper(j,BaseTime(h)+Abs(gx-h.goal)/speed,-1);
            }
            while(queued>0){
                int v=Pop();var path=option[v];
                if(path.source==b.floor)continue;
                for(int j=firstIn[path.source];j>=0;j=inNext[j])if(!closed[j]){
                    var arc=option[j];
                    if(path.target==arc.source)continue;
                    float between=Abs(path.origin-arc.goal)/speed;
                    Cheaper(j,BaseTime(arc)+between+value[v],v);
                }
            }
            int pick=-1;float cost=float.PositiveInfinity;
            for(int i=begin[b.floor];i<begin[b.floor+1];i++){
                float score=value[i]+Abs(b.x-option[i].origin)/speed;
                if(score<cost){pick=i;cost=score;}
            }
            return pick;
        }
        internal void Begin(int budget){
            remainingBudget=Math.Max(0,budget);steps=shots=extensions=rejected=ceilings=Excluded=Rerouted=0;Upper=0;
        }
        // Candidate transitions are validated lazily. Invalidating an edge
        // only affects this solve. A new pose can make it executable later.
        internal Plan Solve(B b,int goal,float gx,D d,int horizon=3,int budget=18000){
            Begin(budget);LastSearches=LastDenied=0;
            boundary=default(LiftBoundary);
            var empty=new Plan{cost=float.PositiveInfinity};
            if(b.floor<0||goal<0||goal==b.floor||b.floor>=graph.Length||goal>=graph.Length||
               horizon<1||b.width<=0||b.height<=0||d.walk<=0)return empty;
            history.Bind(b,d);Prepare(b.floor,goal,gx);
            bool preserve=true;
            for(int pass=0;pass<12&&remainingBudget>0;pass++){
                int pick=Route(b,goal,gx,d.walk,preserve);
                if(pick<0&&!preserve&&(history.Current>0||handoff.Changes>0))pick=Route(b,goal,gx,d.walk,false,true);
                if(pick<0){
                    // A change of reachability can require backtracking.
                    // Relax the executed prefix only when no route remains.
                    if(preserve){preserve=false;continue;}
                    break;
                }
                var result=new Plan();
                int travel=0;bool usedDash=false;
                var pose=b;
                bool failed=false;
                for(int j=pick;j>=0&&result.depth<horizon;j=successor[j]){
                    var h=option[j];
                    if(h.op>3||scene.decks[h.source].pad){
                        result.boundary=true;
                        result.cost+=value[j];
                        return result;
                    }
                    float aim=successor[j]<0?gx:option[successor[j]].origin;
                    Move m;B end;
                    if(!TryCross(pose,h,aim,d,result.depth==0?2:1,out m,out end)){
                        if(Limited)return empty;
                        invalid[j]=true;LastDenied++;failed=true;break;
                    }
                    if(result.depth==0)result.first=m;
                    result.depth++;extensions++;
                    result.cost+=m.cost+h.price;
                    travel+=Duration(pose,m,d);usedDash|=m.boost>=0;
                    pose=end;
                    if(pose.floor==goal){
                        result.complete=true;result.cost+=Abs(gx-pose.x)/d.walk;
                        return result;
                    }
                    if(successor[j]<0)return empty;
                    if(scene.decks[pose.floor].pad){
                        Link claim=option[successor[j]];
                        if(claim.op==4 && claim.source==pose.floor && !scene.decks[claim.target].pad)
                            boundary=new LiftBoundary{active=true,promise=claim,contact=pose,future=value[successor[j]],ticks=travel,boost=usedDash};
                        // Report only the prefix the world actually rolled.
                        // The incoming action owns no controls after contact.
                        result.boundary=true;
                        result.cost+=value[successor[j]];
                        return result;
                    }
                    if(result.depth==horizon){
                        result.cost+=value[successor[j]]+Abs(aim-pose.x)/d.walk;
                        return result;
                    }
                }
                if(!failed)return empty;
            }
            return empty;
        }
        readonly float[] lanes=new float[8];
        static readonly int[] liftTurns={0,14,22,29,37,44,51};
        static readonly int[] liftJumps={-1,20,28,34,41};
        // Evaluate the actual upward motion only after it has been seen.
        // Never issue a synthetic takeoff for a spring. Project possible
        // ascent columns from the underside endpoints and the body width.
        internal Plan Launch(B live,int support,int goal,float gx,D d,int budget=18000){
            Begin(budget);LastSearches=LastDenied=0;
            var choice=new Plan{cost=float.PositiveInfinity,boundary=true};
            if(support<0||support>=graph.Length||goal<0||goal>=graph.Length||goal==support||
               live.floor>=0||live.vy<=0||live.width<=0||live.height<=0||d.walk<=0)return choice;
            var root=live;root.floor=support;
            history.Bind(live,d);
            // No extrapolation before a live residual has been measured.
            bool measured=live.extra!=null&&live.extra.Length>0&&live.extra[0]>0&&live.extraAt==0;
            if(measured){
                Upper=ReachEvidence.Envelope(live,d);
                history.Takeoff(support,Upper);
            }
            Prepare(support,goal,gx);
            int first=Route(root,goal,gx,d.walk,true);
            if(first<0)first=Route(root,goal,gx,d.walk,false);
            if(first<0&&(history.Current>0||handoff.Changes>0))first=Route(root,goal,gx,d.walk,false,true);
            int laneCount=scene.Corridors(live,lanes);
            // Use at most four landings; retain time to evaluate a detour.
            int candidates=0;
            while(first>=0&&candidates<4&&remainingBudget>0){
                var h=option[first];var surface=scene.decks[h.target];
                if(h.op==4&&!surface.pad){
                    int per=candidates==0?9200:3200;
                    int stop=Math.Max(0,remainingBudget-per);candidates++;
                    float after=successor[first]<0?gx:option[successor[first]].origin;
                    float aim=surface.Center(h.goal,live.width+.09f);
                    Move best=new Move();float price=float.PositiveInfinity;
                    // Search direct departure, aligned lift and offset lift.
                    // Delay is a lateral switch time, independent of jump timing.
                    for(int j=0;j<liftTurns.Length&&remainingBudget>stop;j++){
                        for(int col=0;col<(j==0?1:laneCount)&&remainingBudget>stop;col++){
                            for(int i=0;i<liftJumps.Length&&remainingBudget>stop;i++){
                                if(i>0&&live.airLeft==0)continue;
                                var m=new Move{edge=h,aim=aim,departure=live.x,lane=lanes[col],
                                    delay=liftTurns[j],boost=-1,second=liftJumps[i]};
                                B touch;if(!Fly(live,d,ref m,0,1,out touch))continue;
                                float score=m.cost+Abs(touch.x-after)/d.walk;
                                if(score>=price)continue;
                                best=m;price=score;
                            }
                        }
                    }
                    if(measured)history.Result(h.source,first-begin[h.source],surface.y,
                        best.valid,remainingBudget>stop);
                    if(best.valid){
                        extensions++;
                        B end;var test=best;
                        if(!Fly(live,d,ref test,0,.96f,out end))price+=24;
                        test=best;
                        if(!Fly(live,d,ref test,0,1.04f,out end))price+=24;
                        float full=price+h.price+(successor[first]<0?0:value[successor[first]]);
                        if(full<choice.cost)choice=new Plan{cost=full,complete=h.target==goal,first=best,depth=1};
                        if(h.target==goal&&h.price<1)break;
                    }else{
                        rejected++;LastDenied++;
                    }
                }
                invalid[first]=true;
                first=Route(root,goal,gx,d.walk,true);
            }
            return choice;
        }
        // Measure the suffix again from the actual pose. Never copy a
        // predicted body into the actuator. Prefer the unchanged plan
        // within a small uncertainty band.
        internal bool Repair(B b,int age,D d,ref Move chosen,int budget=1600){
            Begin(budget);
            if(b.floor>=0||b.dashLeft>0||age<1||age>=118||!chosen.valid)return false;
            var targetDeck=scene.decks[chosen.edge.target];
            Move best=chosen;B end;float value=float.PositiveInfinity;
            bool accepted=Fly(b,d,ref best,age,1,out end);
            if(accepted)value=best.cost-4;
            if(accepted&&targetDeck.Margin(end.x)>b.width+.08f){chosen=best;return true;}
            for(int i=0;i<3&&remainingBudget>0;i++)for(int j=0;j<4&&remainingBudget>0;j++){
                if(j>0&&b.airLeft==0)continue;
                if(j>0&&b.vy>.185f)continue;
                var m=chosen;
                if(i==1)m.aim=targetDeck.Center(b.x,b.width+.16f);
                if(i==2)m.aim=(targetDeck.l+targetDeck.r)*.5f;
                m.delay=age;m.second=j==0?-1:age+(j-1)*5;
                if(m.boost<age||!b.canDash)m.boost=-1;
                if(!Fly(b,d,ref m,age,1,out end)||m.cost>=value)continue;
                best=m;value=m.cost;
            }
            if(float.IsInfinity(value))return false;
            chosen=best;return true;
        }
    }
}
