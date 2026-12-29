using System;
namespace SkulGym {
    // Wait for a failed command to be acknowledged, then consider one
    // opportunity with the *current* held keys, geometry and combat goal.
    internal sealed class PursuitGate {
        internal const int Lifetime=24;
        internal enum Status {
            Idle, Tentative, Gap, NoEcho, Changed, Superseded, Actuated, Expired,
            Waiting, Resource, Confidence, Offer
        }
        internal struct Frame {
            internal int tick,room,version,epoch,actor,command,held,surface,remaining,events;
            internal bool ground,passable,visible,ready,controllerChanged,active;
            internal string form;
        }
        internal struct Receipt {
            internal Status state;
            internal int origin,age,kind;
            internal bool newEdge;
        }
        Frame pending;
        int issued=-1,prior,action;
        bool active;
        internal void Reset(){active=false;issued=-1;prior=action=0;pending=default(Frame);}
        static bool Edge(Frame x){return (x.command&16)!=0&&(x.held&16)==0;}
        static int Kind(Frame x){return x.ground?((x.command&8)!=0?ArrivalWindow.Down:ArrivalWindow.Ground):ArrivalWindow.Air;}
        Status Reason(Frame x,ActivationHistory.Odds estimate){
            if(issued!=x.tick-1||!x.visible)return Status.Gap;
            if(x.held!=prior)return Status.NoEcho;
            if(x.room!=pending.room||x.epoch!=pending.epoch||x.form!=pending.form||x.controllerChanged||
                x.actor!=pending.actor||x.version!=pending.version||x.ground!=pending.ground||
                x.ground&&x.surface!=pending.surface)return Status.Changed;
            if(x.events!=pending.events)return Status.Actuated;
            if(x.tick-pending.tick>Lifetime)return Status.Expired;
            if(Edge(x))return Status.Superseded;
            if(!x.ready||!x.active||(x.held&16)!=0||(x.command&~3)!=0)return Status.Waiting;
            if(x.ground?(x.surface<0||action==ArrivalWindow.Down&&!x.passable):x.remaining<1)return Status.Resource;
            if(!(estimate.chance>=.8&&estimate.chance<=1)||estimate.count<3)return Status.Confidence;
            return Status.Offer;
        }
        internal Receipt Advance(Frame x,ActivationHistory.Odds estimate){
            if(x.tick<0||x.tick<=issued)throw new InvalidOperationException("pursuit order");
            var state=active?Reason(x,estimate):Status.Idle;
            var result=new Receipt{state=state,origin=active?pending.tick:-1,age=active?x.tick-pending.tick:-1,kind=active?action:0};
            active=state==Status.Waiting||state==Status.Resource||state==Status.Confidence;
            if(Edge(x)&&x.visible&&x.ready&&!x.controllerChanged&&x.actor!=0&&x.active){
                active=true;pending=x;action=Kind(x);result.newEdge=true;
                if(state==Status.Idle){result.state=Status.Tentative;result.origin=x.tick;result.age=0;result.kind=action;}
            }
            issued=x.tick;prior=x.command;
            return result;
        }
    }
}
