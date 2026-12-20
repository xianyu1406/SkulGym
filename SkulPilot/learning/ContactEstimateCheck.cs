using System;
namespace SkulGym {
    class ContactEstimateCheck {
        static int checks=0;
        static void Must(bool valid){checks++;if(!valid)throw new Exception("contact invariant #"+checks);}
        static void Main(){
            var c=new ContactEstimate();int rows=0,miss=0,bad=0;
            var rng=new Random(347491);
            for(int seq=0;seq<1000;seq++){
                int id=rng.Next();float r=.15f+(float)rng.NextDouble()*.79f;
                float h=.62f+(float)rng.NextDouble()*1.7f;
                float reach=.8f+(float)rng.NextDouble()*2;
                float x=reach*(.37f+.6f*(float)rng.NextDouble());
                float dy=-h*.65f*(float)rng.NextDouble();
                bool facing=(seq&1)==0;
                c.Reset();float hp=2000;
                for(int f=1;f<=210;f++){
                    // Productive attack, even if it happens to face backwards.
                    if(f%31==0)hp-=10;
                    c.Observe(f,2,id,"a",hp,x,dy,r,true,true,false);
                    Must(c.Keep(x,dy,h,h,reach,facing));
                }
                c.Reset();
                for(int f=1;f<=200;f++){
                    // Movement or blocked states do not create negative evidence.
                    c.Observe(f,2,id,"a",100,x,dy,r,f%2==0,false,false);
                    Must(c.Keep(x,dy,h,h,reach,facing));
                }
                c.Reset();int when=-1;
                for(int f=1;f<=250;f++){
                    c.Observe(f,1,id,"a",100,x,dy,r,true,true,f%8==1);
                    if(!c.Keep(x,dy,h,h,reach,facing)){when=f;break;}
                }
                Must(when>0);Must(c.shifts==1);rows++;
                if(!facing){bad++;Must(when<=43);}else miss++;
                c.Observe(when+1,1,id,"a",97,x,dy,r,true,true,false);
                Must(c.recovered==1);Must(c.Scale()==1);
                c.Observe(when+2,1,id+1,"a",70,x,dy,r,true,true,false);
                Must(c.recovered==1);Must(c.Scale()==1);
            }
            // Damage and aiming feedback must not transfer between targets,
            // controlled body types, rooms or game instances.
            for(int i=0;i<4;i++){
                c.Reset();
                for(int f=0;f<=100;f++)c.Observe(f,10,10,"a",100,1,0,.4f,true,true,false);
                Must(c.Scale()<1);
                c.Observe(i==0?0:101,i==1?11:10,i==2?33:10,i==3?"b":"a",100,1,0,.4f,true,true,false);
                Must(c.Scale()==1);
            }
            Console.WriteLine("PASS contact probes "+rows+", side "+bad+", reach "+miss+", checks "+checks);
        }
    }
}
