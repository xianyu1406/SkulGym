using System;
namespace SkulGym {
    // Observer only. Compare subsequent *observed* attacks with the original
    // body and a short constant-velocity extrapolation. Neither is a simulated
    // alternative world: enemy reactions and unobserved contacts can differ.
    internal static class ShadowContact {
        static int start=-1000,room=-1,prior;
        static float ox,oy,px,py,w,h;
        internal static void Reset(){start=-1000;room=-1;prior=0;}
        static bool Covered(State s,float x,float y,float half,float height){
            var a=s.sweeps;
            if(a!=null)for(int i=0;i+4<a.Length;i+=5){
                if(x-half>a[i+2]||x+half<a[i]||y-height>a[i+3]||y+height<a[i+1])continue;
                if(Footprint.Overlap(s.sweepAxes,i/5,x-.5f*(a[i]+a[i+2]),y-.5f*(a[i+1]+a[i+3]),half,height))return true;
            }
            a=s.triggers;
            if(a!=null)for(int i=0;i+5<a.Length;i+=6){
                if(a[i+1]<-1||a[i+1]>1||a[i+4]-a[i+2]<.01f||a[i+5]-a[i+3]<.01f)continue;
                if(x-half>a[i+4]||x+half<a[i+2]||y-height>a[i+5]||y+height<a[i+3])continue;
                if(Footprint.Overlap(s.triggerAxes,i/6,x-.5f*(a[i+2]+a[i+4]),y-.5f*(a[i+3]+a[i+5]),half,height))return true;
            }
            a=s.projectiles;
            if(a!=null&&s.orbSizes!=null)for(int i=0;i+5<a.Length;i+=6){
                if(a[i+5]<=0||s.orbSizes[i/3]<=0||s.orbSizes[i/3+1]<=0)continue;
                if(Math.Abs(s.x+a[i]-x)<=half+s.orbSizes[i/3]&&Math.Abs(s.y+a[i+1]-y)<=height+s.orbSizes[i/3+1])return true;
            }
            return false;
        }
        internal static void Mark(State s,int key,float[] target){
            if(room!=s.room||s.blocked||s.dialogue||s.hp<=0||s.frame<start){
                prior=0;start=-1000;room=s.room;
            }
            int age=s.frame-start;
            if(age>0&&age<=24){
                target[96]=age;
                target[97]=Covered(s,ox,oy,w,h)?1:0;
                target[98]=Covered(s,ox+px*age,oy+py*age,w,h)?1:0;
                target[99]=Covered(s,s.footX,s.footY+s.bodyHeight*.5f,s.halfWidth,s.bodyHeight*.5f)?1:0;
                target[100]=0;
                if(s.projectiles!=null && s.orbSizes!=null)
                    for(int j=0;j<s.projectileCount;j++)
                        if(s.projectiles[j*6+5]>0&&(s.orbSizes[2*j]<=0||s.orbSizes[2*j+1]<=0) &&
                           Math.Abs(s.x+s.projectiles[j*6]-ox)<5&&Math.Abs(s.y+s.projectiles[j*6+1]-oy)<4){target[100]=1;break;}
            }
            if((key&32)!=0 && (prior&32)==0&&s.hp>0&&!s.blocked&&!s.dialogue){
                start=s.frame;ox=s.footX;oy=s.footY+s.bodyHeight*.5f;w=s.halfWidth;h=s.bodyHeight*.5f;
                px=s.vx/60f;py=s.vy/60f;
            }
            prior=key;
        }
    }
}
