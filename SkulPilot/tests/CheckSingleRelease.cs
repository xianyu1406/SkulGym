// Standalone compile target, independent of any game DLL. The actors below
// expose just the fields read by the real submission/acknowledgement code.
using System;
using System.IO;

namespace SkulGym {
    internal static class JumpWitness {
        internal const int Read=1;
        internal struct Sample {internal int flags,epoch,groundJumps,airJumps,drops,other;}
    }
    internal sealed class State {
        internal int frame,held,room,playerId,sampled;
        internal string skull,map;
        internal float hp=1,halfWidth=.25f,bodyHeight=1;
        internal bool transformed,grounded;
        internal JumpWitness.Sample jumpEvidence;
    }
    internal sealed partial class Walk {
        const int L=1,R=2,D=8,J=16;
        internal sealed class Floor {internal int id;}
        internal sealed class Hop {
            internal Floor a,b;internal float from,to;internal int op;internal bool guided;
            internal ContactPlanner.Move control;
        }
        int begin,plannedAt,lastCommand,nextRepair,phaseMask,expectedAt,jumpAt,lastDrop;
        float planWidth,planHeight;
        internal MotionWorld world;
        internal string map,planHead;
        internal int room,version;
        internal ContactPlanner.Plan plan;
        internal Hop active;
        internal MotionWorld.Body expectedFoot;
        static MotorFrame Motor(State s,int id){return new MotorFrame{valid=s.hp>0};}

        internal static partial class ReleaseStudy {
            static int tick,n;
            static StreamWriter Tab(string dir,string name,string header){return new StreamWriter(new MemoryStream());}
            static int Choose(Walk actor,State s,int key,bool terminal){return key;}
            static void Need(bool ok,string why){n++;if(!ok)throw new InvalidDataException(why);}
            static void Try(int variant){
                buttons=new BinaryWriter(new MemoryStream());
                outcome=new StreamWriter(new MemoryStream());
                submitted=finished=totalOffers=0;armed=false;
                enabled=variant!=20&&variant!=27;considered=false;
                Walk w=new Walk{world=new MotionWorld(new[]{
                    new MotionWorld.Deck(-5,5,3,true),new MotionWorld.Deck(-5,5,0)},new float[0],new float[0]),
                    room=1,version=3,map="map",active=new Hop{guided=true,a=new Floor{id=0},b=new Floor{id=1}}};
                var b=new MotionWorld.Body{x=0,y=3,facing=1,height=1,width=.25f,floor=0,ignore=-1,airLeft=1};
                var d=MotionFeedback.Dynamics.Default;
                var s=new State{frame=50,room=1,map="map",playerId=5,skull="active",sampled=262143,grounded=true};
                var q=new MovementReceipt.Observation{
                    tick=50,room=1,graph=3,form="active",actor=5,generation=3,floor=0,source=0,target=1,goal=1,operation=2,
                    age=8,readable=true,grounded=true,requested=true,guided=true,canStart=true,quiet=true,priorReleased=true};
                var move=new ContactPlanner.Move{valid=true,edge=new ContactPlanner.Link(0,1,2,0,0,0,0),second=-1,boost=-1};
                var plan=new ContactPlanner.Plan{first=move,complete=true,depth=1};
                var decision=ReleaseAssessment.Evaluate(w.world,b,d,move,q.age,plan,new JointHorizon(),0,0,false,false,false);
                Need(decision.reason=="review","example");
                if(variant==1)s.frame=23880;
                if(variant==2)q.operation=1;
                if(variant==3)decision.reason="blocked";
                if(variant==4||variant==26||variant==27)q.issued=8;
                if(variant==21)q.issued=1;
                if(variant==22)q.issued=2;
                if(variant==23)decision.kept.leave=2;
                if(variant==24)decision.updated.first=0;
                if(variant==25)decision.key=16;
                int v=Submit(w,s,q,plan,decision,b,d,variant==4);
                bool expected=variant==0||(variant>=5&&variant<20)||variant==26;
                Need(considered==(expected||variant==20||variant==27),"take first only");
                if(!enabled){
                    Need(!armed&&v==q.issued&&!w.plan.complete,"hold has no side effect");
                    Need(Submit(w,s,q,plan,decision,b,d,false)==q.issued&&!armed&&submitted==0,"hold remains single");
                }
                Need((v==24)==expected&&submitted==(expected?1:0),"offer condition");
                Need(w.begin==0&&!w.plan.complete,"no early commit");
                if(expected){
                    Need(Submit(w,s,q,plan,decision,b,d,false)==q.issued,"one action");
                    s.frame++;s.grounded=false;s.held=v;
                    s.jumpEvidence=new JumpWitness.Sample{flags=1,epoch=3,drops=1};
                    if(variant==5)s.jumpEvidence.drops=0;
                    if(variant==6)s.held=0;
                    if(variant==7)s.room=2;
                    if(variant==8)s.map="next";
                    if(variant==9)s.grounded=true;
                    if(variant==10)s.jumpEvidence.epoch++;
                    if(variant==11)s.jumpEvidence.groundJumps=1;
                    if(variant==12)s.playerId=99;
                    if(variant==13)s.skull="swapped";
                    if(variant==14)s.transformed=true;
                    if(variant==15)w.version=42;
                    if(variant==16)w.active=null;
                    if(variant==17)s.hp=0;
                    if(variant==18)s.frame++;
                    Acknowledge(w,s,variant==19?0:v);
                    Need(finished==1&&!armed,"single response");
                    Need(w.plan.complete==(variant==0||variant==26),"unsafe suffix");
                    if(variant==0||variant==26){
                        Need(w.begin==50&&w.lastDrop==50&&w.jumpAt==50&&w.expectedAt==51&&
                            w.nextRepair==56&&w.phaseMask==24&&w.active.b.id==1,"alignment");
                    }
                    Acknowledge(w,s,v);
                    Need(finished==1,"duplicate acknowledgement");
                }
                FinishChecks();
            }
            public static int Main(string[] args){
                try{
                    for(int k=0;k<28;k++)Try(k);
                    for(int mask=0;mask<16384;mask++){
                        var result=new ReleaseAssessment.Result{reason="review",key=24,
                           updated=new ReleaseAssessment.Path{first=24},kept=new ReleaseAssessment.Path{leave=-1}};
                        Need(Eligible(10,2,mask,false,false,result)==(mask==0||mask==8),"motion alphabet");
                        Need(!Eligible(10,2,mask,true,false,result)&&!Eligible(10,2,mask,false,true,result),"cannot repeat");
                        Need(!Eligible(23880,2,mask,false,false,result)&&!Eligible(10,1,mask,false,false,result),"edge type");
                    }
                    Console.WriteLine("PASS "+n+" checks across 28 isolated cases and 16384 masks");
                    return 0;
                }catch(Exception ex){Console.Error.WriteLine(ex.Message);return 1;}
            }
        }
    }
}
