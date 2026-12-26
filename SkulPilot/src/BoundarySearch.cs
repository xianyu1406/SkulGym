using System;
namespace SkulGym {
    // Compare two exit hypotheses using attained position, not just issued commands.
    // Consume effort only while the character is actually instructed to travel.
    internal sealed class BoundarySearch {
        bool assigned;
        int frame,zone,preferred,dir,discarded;
        string area;
        double min,max,front,effort;
        public int Excluded {get{return discarded;}}
        public double Effort {get{return effort;}}
        public void Reset(){assigned=false;effort=0;discarded=0;dir=0;}
        public int Choose(int stamp,int room,string map,int hint,float left,float right,
                          float position,float width,int activeDirection,float delta){
            if((hint!=1&&hint!= -1)||right<=left||width<=0||delta<0||
                Double.IsNaN(left+right+position+width+delta)||Double.IsInfinity(left+right+position+width+delta)){
                Reset();return hint==1||hint== -1?hint:0;
            }
            bool moved=assigned&&(Math.Abs(min-left)>width||Math.Abs(max-right)>width);
            if(!assigned||stamp<=frame||zone!=room||area!=map||preferred!=hint||moved){
                assigned=true;zone=room;area=map;frame=stamp;preferred=hint;min=left;max=right;
                dir=hint;front=position;effort=0;discarded=0;
                return dir;
            }
            bool continuous=stamp==frame+1;
            frame=stamp;
            if(dir==0)return 0;
            if(dir*(position-front)>=width*.25){
                front=position;effort=0;
            }else if(continuous&&activeDirection==dir&&delta>0){
                effort+=Math.Min(.1,delta);
            }
            // Give motion a chance to resume through jumps or a short obstruction.
            if(effort>=2.0){
                discarded|=dir<0?1:2;
                dir=discarded==3?0:-dir;
                front=position;effort=0;
            }
            return dir;
        }
    }
}
