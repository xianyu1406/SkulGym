// Independent adapter to the pre-existing TripBudget. No game libraries.
using System;
using System.IO;
using System.Text;
using SkulGym;

internal static class PriceHistory {
    static void Need(bool q,string name){if(!q)throw new InvalidDataException(name);}
    static float F(BinaryReader r){
        float v=r.ReadSingle();
        Need(!float.IsNaN(v)&&!float.IsInfinity(v),"numeric observation");
        return v;
    }
    public static int Main(string[] args){
        try{
            Need(args.Length==2,"paths");
            using(var f=new BinaryReader(File.OpenRead(args[0])))
            using(var w=new BinaryWriter(new FileStream(args[1],FileMode.CreateNew,FileAccess.Write))){
                Need(Encoding.ASCII.GetString(f.ReadBytes(8))=="SGPATH01","format");
                int n=f.ReadInt32(),measured=0;
                Need(n>0&&n<=2000000,"control count");
                w.Write(Encoding.ASCII.GetBytes("SGPATH02"));w.Write(n);
                var owner=new TripBudget();
                for(int tick=0;tick<n;tick++){
                    int room=f.ReadInt32();
                    float loss=F(f);
                    int flags=f.ReadByte();
                    Need(flags<=15,"marks");
                    owner.Begin(tick,room,loss,(flags&1)==1);
                    if((flags&2)==0)continue;
                    measured++;
                    int id=f.ReadInt32();
                    float x=F(f),y=F(f),gx=F(f),gy=F(f),gain=F(f);
                    int count=f.ReadInt32();
                    Need(count>0&&count<1000&&id!=0&&gain>0,"opportunity");
                    const float width=.75f,reach=1f,speed=5f/60f;
                    float delta=float.PositiveInfinity;
                    for(int j=0;j<count;j++)
                        delta=Math.Min(delta,TripBudget.Detour(x,y,gx,gy,F(f),F(f),reach));
                    float d=TripBudget.Distance(x,y,gx,gy);
                    var q=owner.Price(id,gx,gy,d,width,delta,speed,gain,(flags&4)!=0);
                    w.Write(tick);w.Write(id);w.Write(owner.Rate);w.Write(d);w.Write(delta);
                    w.Write(q.opportunity);w.Write(q.exposure);w.Write(q.defer);
                    if((flags&8)!=0)owner.Attempt(id,gx,gy,d,width);
                }
                w.Write(-1);w.Write(measured);
                Need(f.BaseStream.Position==f.BaseStream.Length,"unexpected end");
                Console.WriteLine("PASS prior pricing "+measured);
            }
            return 0;
        }catch(Exception ex){Console.Error.WriteLine(ex.Message);return 1;}
    }
}
