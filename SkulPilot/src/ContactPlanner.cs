using System;
using System.Collections.Generic;
using B=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;

namespace SkulGym {
    // Rolling sequences of control primitives on measured surfaces. A graph
    // edge proposes a contact. A simulated first landing decides feasibility.
    internal sealed class ContactPlanner {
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
            internal float departure,aim,arrival,cost;
            internal bool valid;
        }
        internal struct Plan {
            internal Move first;
            internal float cost;
            internal int depth;
            internal bool complete;
        }
        struct Node {
            internal B body;
            internal int depth,parent;
            internal Move first;
            internal float score,paid;
            internal bool used;
        }
        readonly MotionWorld scene;
        readonly Link[][] graph;
        readonly float[] remaining;
        readonly bool[] settled;
        readonly Node[] beam=new Node[64];
        readonly float[] offsets=new float[7];
        readonly int[] choices=new int[8];
        readonly float[] order=new float[8];
        static readonly int[] repeats={-1,15,21,25,30};
        static readonly int[] shifts={0,10,18,26,34};
        int destination,remainingBudget;
        float target;
        internal int steps,shots,extensions,rejected,ceilings;
        internal bool Limited {get{return remainingBudget<=0;}}
        internal ContactPlanner(MotionWorld world,Link[][] routes){
            scene=world;graph=routes;
            if(world.decks.Length!=graph.Length)throw new ArgumentException("graph size");
            remaining=new float[graph.Length];settled=new bool[graph.Length];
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
            if(h.op<0||h.op>3||scene.decks[h.source].pad||scene.decks[h.target].pad)return false;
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
        void LowerGuide(int goal){
            for(int j=0;j<graph.Length;j++){remaining[j]=float.PositiveInfinity;settled[j]=false;}
            remaining[goal]=0;
            for(int i=0;i<graph.Length;i++){
                float best=float.PositiveInfinity;int p=-1;
                for(int j=0;j<graph.Length;j++)if(!settled[j]&&remaining[j]<best){
                    best=remaining[j];p=j;
                }
                if(p<0)break;
                settled[p]=true;
                for(int j=0;j<graph.Length;j++)if(!settled[j]){
                    foreach(var h in graph[j])if(h.target==p)
                        remaining[j]=Math.Min(remaining[j],best+BaseTime(h));
                }
            }
        }
        float Tail(int floor,float x,float speed,out float guide){
            if(floor==destination){guide=target;return Abs(x-target)/speed;}
            float best=float.PositiveInfinity;guide=x;
            foreach(var h in graph[floor]){
                float price=BaseTime(h)+remaining[h.target]+Abs(x-h.origin)/speed;
                if(price<best){best=price;guide=h.origin;}
            }
            return best;
        }
        int Propose(int node,float speed){
            var b=beam[node].body;int n=0;
            var outgoing=graph[b.floor];
            for(int k=0;k<outgoing.Length;k++){
                var h=outgoing[k];float next;
                if(h.op==4||float.IsInfinity(remaining[h.target]))continue;
                bool loop=false;
                for(int v=node;v>=0;v=beam[v].parent)if(beam[v].body.floor==h.target){loop=true;break;}
                if(loop)continue;
                float rank=Abs(b.x-h.origin)/speed+BaseTime(h)+Tail(h.target,h.goal,speed,out next);
                int at=n;
                while(at>0 && rank<order[at-1]){
                    if(at<order.Length){order[at]=order[at-1];choices[at]=choices[at-1];}
                    at--;
                }
                if(at<order.Length){
                    order[at]=rank;choices[at]=k;if(n<order.Length)n++;
                }
            }
            return n;
        }
        internal void Begin(int budget){
            remainingBudget=Math.Max(0,budget);steps=shots=extensions=rejected=ceilings=0;
        }
        internal Plan Solve(B b,int goal,float gx,D d,int horizon=3,int budget=18000){
            Begin(budget);
            var result=new Plan{cost=float.PositiveInfinity};
            if(b.floor<0||goal<0||goal==b.floor||b.floor>=graph.Length||goal>=graph.Length||
               horizon<1||b.width<=0||b.height<=0||d.walk<=0)return result;
            destination=goal;target=gx;LowerGuide(goal);
            if(float.IsInfinity(remaining[b.floor]))return result;
            beam[0]=new Node{body=b,parent=-1};
            int size=1;
            for(int pass=0;pass<12&&remainingBudget>0&&size<beam.Length;pass++){
                int i=-1;float best=float.PositiveInfinity;
                for(int j=0;j<size;j++)if(!beam[j].used&&beam[j].score<best){
                    i=j;best=beam[j].score;
                }
                if(i<0)break;
                beam[i].used=true;var cur=beam[i];int src=cur.body.floor;
                if(cur.paid>=result.cost)continue;
                int count=Propose(i,d.walk);
                bool extended=false;
                int cap=cur.depth==0?5:3;
                for(int j=0;j<Math.Min(count,cap)&&size<beam.Length&&remainingBudget>0;j++){
                    var h=graph[src][choices[j]];float next;
                    Tail(h.target,h.goal,d.walk,out next);
                    B arrival;Move m;
                    if(!TryCross(cur.body,h,next,d,cur.depth==0?2:1,out m,out arrival))continue;
                    float cost=cur.paid+m.cost+h.price;
                    float estimate=cost+Tail(arrival.floor,arrival.x,d.walk,out next);
                    var head=cur.depth==0?m:cur.first;
                    bool done=arrival.floor==goal;
                    int depth=cur.depth+1;
                    extended=true;extensions++;
                    if(done||depth>=horizon){
                        if(estimate<result.cost)
                            result=new Plan{cost=estimate,first=head,complete=done,depth=depth};
                    }else{
                        beam[size++]=new Node{body=arrival,parent=i,depth=depth,paid=cost,score=estimate,first=head};
                    }
                    if(done&&h.price<1&&cost<26)break;
                }
                // A failed suffix is evidence against this sequence, not
                // against the same first landing followed by another move.
                if(cur.depth>0&&!extended)beam[i].score+=90;
            }
            // A bounded search may stop with only a prefix. Prefer a
            // verified horizon. Do not export a fully explored dead end.
            if(!result.first.valid)for(int i=1;i<size;i++){
                var n=beam[i];
                if(!n.used&&n.score<result.cost)
                    result=new Plan{cost=n.score,first=n.first,depth=n.depth};
            }
            return result;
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
