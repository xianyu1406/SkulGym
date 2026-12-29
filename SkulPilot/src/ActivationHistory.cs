using System;
using System.Collections.Generic;
using System.IO;
using System.Text;

namespace SkulGym {
    // A read-only conditional count table. State names are opaque feature
    // values from the adapter, not commands or predefined branches.
    internal sealed class ActivationHistory {
        internal struct Odds {
            internal int count;
            internal double chance;
            internal Odds(double p,int n){chance=p;count=n;}
        }
        struct Group {
            internal int n,s;
            internal Group(int hits,int total){s=hits;n=total;}
            internal void Merge(Group g){n=checked(n+g.n);s=checked(s+g.s);}
            internal double Mean(double center){return (s+2*center)/(n+2.0);}
        }
        sealed class Bank {
            internal readonly Dictionary<string,Group> known=new Dictionary<string,Group>(StringComparer.Ordinal);
            internal Group total;
        }
        readonly Bank[] store={new Bank(),new Bank()};
        Group all;
        internal int Examples {get{return all.n;}}
        static void Check(bool condition){if(!condition)throw new InvalidDataException("activation statistics");}
        internal static ActivationHistory Load(Stream input){
            var f=new BinaryReader(input);
            Check(Encoding.ASCII.GetString(f.ReadBytes(8))=="SGRATES1");
            var history=new ActivationHistory();
            int groups=f.ReadInt32();Check(groups>0&&groups<=2048);
            for(int i=0;i<groups;i++){
                int blocked=f.ReadByte();Check(blocked<2);
                var bank=history.store[blocked];
                int n=f.ReadInt32();Check(n>=0&&n<=1024);
                var bytes=f.ReadBytes(n);Check(bytes.Length==n);
                var state=new UTF8Encoding(false,true).GetString(bytes);
                var g=new Group(f.ReadInt32(),f.ReadInt32());
                Check(g.s>=0&&g.s<=g.n&&g.n>0&&g.n<=10000000&&!bank.known.ContainsKey(state));
                bank.known.Add(state,g);bank.total.Merge(g);history.all.Merge(g);
            }
            Check(f.ReadInt32()==history.all.s&&f.ReadInt32()==history.all.n&&f.BaseStream.ReadByte()==-1);
            return history;
        }
        internal Odds Score(bool blocked,string name){
            Bank group=store[blocked?1:0];Group leaf;
            group.known.TryGetValue(name??"",out leaf);
            return new Odds(leaf.Mean(group.total.Mean(all.Mean(.5))),leaf.n);
        }
    }
}
