using System;
namespace SkulGym {
    // Projections of static bonuses. No events, random rolls or target-side
    // resistance are generated here. Element and motion bonuses may overlap.
    internal struct StatLine {
        internal double constant,fixedAmount,product,point;
        internal int form;
        internal double Final() {
            if(form==2)return product;
            double factor=product*(1+point);
            return form==1?factor:constant*factor+fixedAmount;
        }
        internal bool Change(int category,double v,int sign){
            if(Double.IsNaN(v)||Double.IsInfinity(v))return false;
            switch(category){
                case 0:constant+=sign*v;break;
                case 1:fixedAmount+=sign*v;break;
                case 2:if(v<=0)return false;product*=sign<0?1/v:v;break;
                case 3:point+=sign*v;break;
                default:return false;
            }
            return true;
        }
    }
    internal static class EffectMath {
        internal static double Speed(double input) {
            // The game's piecewise interpolation composes the bends in order.
            double speed=input;
            for(int i=1;i<=5;i++){
                double cutoff=1+.1*i;
                if(speed>cutoff)speed=cutoff+(speed-cutoff)*(1-.05*i);
            }
            return speed;
        }
        internal static double Attack(double[] v,int channel){
            // Channels: physical/magical x basic/skill/other x projectile/not.
            double value=v[channel/6];
            int kind=(channel%6)/2;
            if(kind<2)value+=v[2+kind]-1;
            if((channel&1)!=0)value+=v[4]-1;
            return Math.Max(.001,value)*Math.Max(.001,v[5]);
        }
        internal static double Relative(double[] old,double[] next,double[] measured,double magic){
            double total=0,weight=0;
            for(int i=0;i<12;i++){
                double primary=(i<6?1-magic:magic);
                int kind=(i%6)/2;
                double prior=primary*(kind==2?.20:.40)*((i&1)==0?.72:.28);
                double mass=measured[i]+prior*900;
                weight+=mass;
                total+=mass*Attack(next,i)/Attack(old,i);
            }
            return Math.Max(.08,Math.Min(10,total/Math.Max(.001,weight)));
        }
    }
}
