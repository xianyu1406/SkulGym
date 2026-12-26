// Compiles together with src/ApproachChoice.cs using the standard C# compiler.
// No game assemblies, user saves or installed content needed.
using System;
using SkulGym;
class ApproachChoiceCheck {
    static int checks;
    static void Is(bool p){
        checks++;
        if(!p)throw new InvalidOperationException("Check "+checks.ToString());
    }
    static int Winner(int[] ids,bool[] visible,float[] x,float[] y,int[] order) {
        var goal=new ApproachChoice();
        foreach(int k in order)goal.Offer(k,ids[k],visible[k],x[k],y[k]);
        return goal.Index<0?0:ids[goal.Index];
    }
    static void Main(){
        var r=new Random(271);
        var none=new ApproachChoice();Is(none.Index==-1);
        none.Offer(4,20,false,float.NaN,1);
        none.Offer(4,20,false,1,float.PositiveInfinity);
        Is(none.Index==-1);
        // Equal geometry has a stable tie break, even for negative local ids.
        none.Offer(2,50,false,0,1);none.Offer(3,-50,false,0,1);Is(none.Index==3);
        none.Offer(1,12,true,6,6);none.Offer(4,19,false,0,0);Is(none.Index==1);
        int[] ids={70,13};int[] f={0,1};int[] b={1,0};
        bool[] flag={false,false};
        // Two equal-value destinations on a line. Approaching one should never
        // switch to the farther one just because observations were reordered.
        for(int side=-1;side<=1;side+=2)for(int k=0;k<500;k++){
            float pos=side*(.001f+k*.011f);
            float[] world={-3-pos,3-pos};
            Is(Winner(ids,flag,world,new float[]{2,2},k%2==0?f:b)==(side<0?70:13));
        }
        for(int m=0;m<30000;m++){
            int n=r.Next(1,17);var u=new int[n];var a=new float[n];var c=new float[n];
            var accept=new bool[n];var seq=new int[n];int ideal=-1;
            for(int i=0;i<n;i++){
                u[i]=1000-2*i;seq[i]=i;accept[i]=r.Next(9)==0;
                a[i]=r.Next(-20,21);c[i]=r.Next(-20,21);
                if(ideal<0){ideal=i;continue;}
                int k=ideal;
                if(accept[i]!=accept[k]){if(accept[i])ideal=i;continue;}
                double gap=a[i]*a[i]+c[i]*c[i]-a[k]*a[k]-c[k]*c[k];
                if(gap<0 || gap==0 && (a[i]<a[k] || a[i]==a[k] && (c[i]<c[k]||c[i]==c[k]&&u[i]<u[k])))ideal=i;
            }
            Is(Winner(u,accept,a,c,seq)==u[ideal]);
            for(int j=n-1;j>0;j--){int k=r.Next(j+1),x=seq[k];seq[k]=seq[j];seq[j]=x;}
            Is(Winner(u,accept,a,c,seq)==u[ideal]);
        }
        Console.WriteLine("PASSED "+checks+" approach comparisons");
    }
}
