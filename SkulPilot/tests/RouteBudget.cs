using System;
using System.IO;
using System.Text;
using System.Collections.Generic;
using B=SkulGym.MotionWorld.Body;
using D=SkulGym.MotionFeedback.Dynamics;
using M=SkulGym.ContactPlanner.Move;
using P=SkulGym.ContactPlanner.Plan;
using Watch=System.Diagnostics.Stopwatch;

namespace SkulGym {
    internal sealed partial class ContactPlanner {
        internal sealed class CandidateList {
            internal struct Offer {
                internal M movement;
                internal B end;
                internal float value;
                internal bool checkedOnce;
            }
            internal readonly bool charge;
            internal readonly Offer[] slots=new Offer[350];
            internal int n,bestIndex,selected,observed,fragile,tests,work,changes,limited,resets;
            internal CandidateList(bool bounded){charge=bounded;}
            internal void Start(){n=0;bestIndex=selected=-1;resets++;}
            internal void Record(M movement,B end,float value){
                if(n==slots.Length||Single.IsInfinity(value)||Single.IsNaN(value))
                    throw new InvalidDataException("invalid candidate bank");
                if(bestIndex<0||value<slots[bestIndex].value)bestIndex=n;
                slots[n++]=new Offer{movement=movement,end=end,value=value};
            }
            internal int Possible(float upper,int tie){
                int k=-1;
                for(int j=0;j<n;j++){
                    if(slots[j].checkedOnce||slots[j].value>upper||slots[j].value==upper&&j>=tie)continue;
                    if(k<0||slots[j].value<slots[k].value)k=j;
                }
                return k;
            }
        }
        internal CandidateList selection;
        internal RouteBudget.Trace routeSteps;

        // Both tests are bounded by the same per-trajectory clock as the original planner.
        // No outcome is called a physical failure because evaluation ran out of work.
        void Rescore(B from,D d,float best,int failures,ref M move,ref B landing){
            var queue=selection;
            if(queue.bestIndex<0||queue.slots[queue.bestIndex].value!=best)
                throw new InvalidDataException("nominal order");
            queue.selected=queue.bestIndex;
            queue.observed++;
            if(failures==0)return;
            queue.fragile++;
            float upper=best+21f*failures;
            queue.slots[queue.bestIndex].checkedOnce=true;
            int index=queue.bestIndex;
            M answer=move;B destination=landing;
            for(;;){
                int j=queue.Possible(upper,index);
                if(j<0)break;
                if(queue.charge&&remainingBudget<273){
                    queue.limited++;
                    return;
                }
                queue.slots[j].checkedOnce=true;
                var offer=queue.slots[j];
                int prior=remainingBudget,oldSteps=steps,oldShots=shots,oldClips=ceilings;
                if(!queue.charge)remainingBudget=273;
                B start=from,temp;
                start.x=offer.movement.departure;
                var left=offer.movement;var right=offer.movement;
                bool lower=Fly(start,d,ref left,0,.965f,out temp);
                bool higher=Fly(start,d,ref right,0,1.035f,out temp);
                if(remainingBudget<=0)throw new InvalidDataException("perturbation incomplete");
                queue.work+=steps-oldSteps;queue.tests++;
                if(!queue.charge){
                    remainingBudget=prior;steps=oldSteps;shots=oldShots;ceilings=oldClips;
                }
                int fail=(lower?0:1)+(higher?0:1);
                float cost=offer.value+21f*fail;
                if(cost<upper||cost==upper&&j<index){
                    upper=cost;index=j;
                    answer=offer.movement;
                    if(!lower)answer.cost+=21;
                    if(!higher)answer.cost+=21;
                    destination=offer.end;
                }
            }
            queue.selected=index;
            if(index!=queue.bestIndex){
                move=answer;landing=destination;queue.changes++;
            }
        }
    }

    internal static class RouteBudget {
        internal struct Leg {
            internal M command;
            internal int from,to,budget;
            internal float start,finish;
        }
        internal sealed class Trace {
            internal readonly Leg[] cells=new Leg[3];
            internal void Record(int j,B b,M m,B arrived,int elapsed){
                Check(j>=0&&j<3&&b.floor==m.edge.source && arrived.floor==m.edge.target,"support");
                if(j>0)Check(cells[j-1].to==b.floor&&cells[j-1].finish==b.x,"subsequent state");
                cells[j]=new Leg{command=m,from=b.floor,to=arrived.floor,budget=elapsed,start=b.x,finish=arrived.x};
            }
        }
        internal struct Data {
            internal P plan;
            internal int key,mode,work;
            internal bool budget;
            internal ContactPlanner.CandidateList choice;
            internal Trace visit;
            internal long elapsed;
        }
        internal static ContactPlanner[] Copies(ContactPlanner p){
            var arms=new ContactPlanner[3];
            for(int i=0;i<arms.Length;i++){
                var copy=p.Fork(true);
                copy.routeSteps=new Trace();
                if(i!=0)copy.selection=new ContactPlanner.CandidateList(i==2);
                arms[i]=copy;
            }
            return arms;
        }
        static void Check(bool q,string s){if(!q)throw new InvalidDataException(s);}
        static int Keys(B b,M m,D d){
            if(!m.valid)return -1;
            float dx=m.departure-b.x;
            if(Math.Abs(dx)>Math.Max(.06f,d.walk*.66f)){
                if(b.wall)return -2;
                return dx<0?1:2;
            }
            return ContactPlanner.Keys(b,m,0,d);
        }
        internal static Data[] Replay(ContactPlanner original,ReplayRoute.Result row,ContactPlanner[] arms,B b,D d){
            var trials=new Data[arms.Length];
            for(int k=0;k<arms.Length;k++){
                int i=(row.index+k)%arms.Length;
                var q=arms[i];
                long stamp=Watch.GetTimestamp();
                var result=q.Solve(b,row.goal,row.gx,d);
                long ticks=Watch.GetTimestamp()-stamp;
                if(i==0)Check(result.Equals(row.actual)&&q.steps==original.steps&&q.Limited==original.Limited,
                           "same baseline and counters");
                Check(q.steps<=18000,"normal ceiling");
                Check(result.first.valid==(result.depth>0),"present leg");
                if(result.depth>0)Check(q.routeSteps.cells[0].command.Equals(result.first),"first leg");
                if(result.complete)Check(q.routeSteps.cells[result.depth-1].to==row.goal,"goal reached");
                trials[i]=new Data{plan=result,mode=i,key=Keys(b,result.first,d),choice=q.selection,
                   visit=q.routeSteps,elapsed=ticks,budget=q.Limited,work=q.steps};
            }
            return trials;
        }
        static void Output(BinaryWriter w,Data r){
            w.Write(r.mode);w.Write(r.work);w.Write(r.key);
            w.Write(r.plan.complete);w.Write(r.plan.boundary);w.Write(r.budget);
            w.Write(r.plan.cost);w.Write(r.plan.depth);w.Write(r.elapsed);
            var q=r.choice;
            if(q==null){
                for(int count=0;count<8;count++)w.Write(0);
                w.Write(-1);w.Write(-1);
            }else{
                w.Write(q.observed);w.Write(q.fragile);w.Write(q.tests);w.Write(q.work);w.Write(q.changes);
                w.Write(q.limited);w.Write(q.resets);w.Write(q.n);w.Write(q.bestIndex);w.Write(q.selected);
            }
            for(int i=0;i<r.plan.depth;i++){
                var c=r.visit.cells[i];var m=c.command;
                w.Write(c.from);w.Write(c.to);w.Write(c.budget);w.Write(c.start);w.Write(c.finish);
                w.Write(m.edge.op);w.Write(m.edge.index);w.Write(m.second);w.Write(m.boost);w.Write(m.delay);
                w.Write(m.frames);w.Write(m.departure);w.Write(m.aim);w.Write(m.arrival);w.Write(m.cost);w.Write(m.lane);
            }
        }
        static void Test(){
            var random=new Random(228);
            for(int trial=0;trial<3000;trial++){
                var list=new ContactPlanner.CandidateList(true);
                list.Start();
                int length=random.Next(1,300);
                int[] loss=new int[length];
                int expected=-1;
                for(int k=0;k<length;k++){
                    var m=new M();var b=new B();loss[k]=21*random.Next(0,3);
                    float v=random.Next(0,80);
                    list.Record(m,b,v);
                    if(expected<0||v+loss[k]<list.slots[expected].value+loss[expected])expected=k;
                }
                int best=list.bestIndex;
                float price=list.slots[best].value+loss[best];
                list.slots[best].checkedOnce=true;
                for(int i=0;;i++){
                    Check(i<length,"loop bound");
                    int j=list.Possible(price,best);
                    if(j<0)break;
                    list.slots[j].checkedOnce=true;
                    float value=list.slots[j].value+loss[j];
                    if(value<price||value==price&&j<best){best=j;price=value;}
                }
                Check(best==expected,"stable lower bound");
            }
            Console.WriteLine("PASS 3000 lists");
        }
        public static int Main(string[] args){
            try{
                if(args.Length==0){Test();return 0;}
                Check(args.Length==2,"input and output");
                using(var src=File.OpenRead(args[0]))
                using(var w=new BinaryWriter(new FileStream(args[1],FileMode.CreateNew,FileAccess.Write))){
                    w.Write(Encoding.ASCII.GetBytes("SGBOUND1"));
                    w.Write(Watch.Frequency);
                    if(src.Length==0){
                        w.Write(0);w.Write(0);w.Write(0);
                        Console.WriteLine("NO INPUT");return 0;
                    }
                    var record=ReplayRoute.Load(src,2);
                    w.Write(record.rows.Count);w.Write(record.attempts);w.Write(record.skipped);
                    foreach(var q in record.rows){
                        w.Write(q.index);w.Write(q.tick);w.Write(q.room);w.Write(q.version);
                        w.Write(q.start);w.Write(q.goal);w.Write(q.x);w.Write(q.y);w.Write(q.gx);
                        w.Write(q.walk);w.Write(q.heading);w.Write(q.wall);
                        foreach(var group in q.assessed)Output(w,group);
                    }
                    Console.WriteLine("VERIFIED "+record.rows.Count+" SKIP "+record.skipped);
                }
                return 0;
            }catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
        }
    }
}
