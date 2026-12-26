using System;
namespace SkulGym {
    // A result screen may load a second, playable map before returning home.
    // Keep confirmation under the UI's control unless the loaded map is known
    // to be a new post-result track and the player actually has control.
    internal sealed class AftermathInput {
        readonly BoundarySearch search=new BoundarySearch();
        int chosenMap,origin;
        bool selected;
        public void Reset(){search.Reset();chosenMap=origin=0;selected=false;}
        public int Choose(int tick,int map,bool entered,bool ownsInput,int ui,int lastHeld,
                          double left,double right,double x,double width,double dt,bool prompt){
            if(!entered||!ownsInput||map==0||right<=left||width<=0||dt<=0||
                Double.IsNaN(x+left+right+width+dt)||Double.IsInfinity(x+left+right+width+dt))return ui;
            if(!selected||map!=chosenMap){
                search.Reset();chosenMap=map;selected=true;
                // Try the longer unexplored side, then use measured displacement.
                origin=right-x>=x-left?1:-1;
            }
            if(prompt)return tick%12==2?1<<11:0;
            int held=(lastHeld&3)==1?-1:(lastHeld&3)==2?1:0;
            int direction=search.Choose(tick,map,"",origin,(float)left,(float)right,(float)x,
                         (float)width,held,(float)dt);
            return direction==0?ui:direction<0?1:2;
        }
    }
}
