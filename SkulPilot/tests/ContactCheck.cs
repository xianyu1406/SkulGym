using System;
using SkulGym;
class ContactCheck {
    static int checks;
    static void Is(bool q){checks++;if(!q)throw new InvalidOperationException("check "+checks);}
    public static int Main(){
        foreach(int other in new int[]{0,-43,18})
        foreach(bool visible in new bool[]{false,true})
        foreach(bool instant in new bool[]{false,true})
        foreach(bool held in new bool[]{false,true})
        foreach(bool grounded in new bool[]{false,true})
        foreach(float x in new float[]{0,.8f,.9f,1.51f,1.62f,7})
        foreach(float y in new float[]{0,1.31f,1.42f,3}){
            bool focused=other==-43;
            bool prompt=other!=0?focused:visible;
            bool before=prompt&&(focused||x<(held?.82f:1.52f))&&(grounded||y<1.32f);
            bool after=OfferContact.Within(-43,other,visible,instant,held,grounded,x,y,false);
            Is(after==(before||focused&&visible&&instant&&!held));
            Is(after==OfferContact.Within(-43,other,visible,instant,held,grounded,-x,-y,false));
        }
        Is(!OfferContact.Within(11,12,true,true,false,true,.1f,.2f,true));
        Is(!OfferContact.Within(0,0,true,true,false,true,.2f,.1f,false));
        Is(OfferContact.Within(10,0,false,true,false,true,.2f,0,true));
        Is(OfferContact.Within(31,31,true,true,false,false,1.8f,2.2f,false));
        Console.WriteLine("Native focus PASS "+checks);return 0;
    }
}
