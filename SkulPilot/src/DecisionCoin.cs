using System;

namespace SkulGym {
    // One pre-generated independent bit per available, non-overlapping decision.
    // Never samples the game's RNG. No extension beyond an assigned horizon.
    internal sealed class DecisionCoin {
        internal const int Length=120;
        byte[] stream;
        int count,next,last,limit;
        internal int Consumed {get{return count;}}
        internal int EligibleAt {get{return next;}}
        internal struct Result {
            internal int index,nextTick,arm;
            internal bool eligible;
        }
        internal void Initialize(byte[] tokens,int budget){
            if(tokens==null||tokens.Length==0||tokens.Length>4096||budget<Length+1||
               tokens.Length*8<(budget+Length-1)/Length)
                throw new ArgumentException("randomization record");
            stream=(byte[])tokens.Clone();count=next=0;last=-1;limit=budget;
        }
        internal Result Observe(int tick,bool opportunity){
            if(stream==null||tick<0||tick<=last||tick>=limit)
                throw new InvalidOperationException("opportunity clock");
            last=tick;
            var result=new Result{index=-1,arm=-1,nextTick=next};
            if(!opportunity||tick<next||tick+Length>=limit)return result;
            if(count>=stream.Length*8)throw new InvalidOperationException("unassigned decision");
            result.eligible=true;result.index=count;
            result.arm=(stream[count/8]>>(count%8))&1;
            next=tick+Length;result.nextTick=next;count++;
            return result;
        }
    }
}
