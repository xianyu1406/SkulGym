// Enumerate all currently displayed opening choices with the production selector.
// This standalone harness tests automatic styles only. It never attaches to a game.
using System;
using System.Linq;
using System.Collections.Generic;
using System.IO;
using System.Web.Script.Serialization;
using System.Globalization;
namespace SkulGym {
#pragma warning disable 0649
    internal static partial class Pilot {
        static string style="";
        static int castleLast=0,castleSelected=0;
        static string Starter(State s){throw new InvalidOperationException("manual focus unsupported in this fixture");}
        internal class OpeningRequest {
            public int dm,coins;
            public string tactic,id;
            public bool supplies;
            public string[] shown;
            public int[] ranks;
        }
        internal static void CompareOpenings(string[] args){
            var loader=new JavaScriptSerializer();
            System.Threading.Thread.CurrentThread.CurrentCulture=CultureInfo.InvariantCulture;
            Environment.SetEnvironmentVariable("PILOT_OPENING",args[0]);
            OpeningEvidence.Load();Evidence.Start(args[1]);
            foreach(var line in File.ReadLines(args[2])){
                var q=loader.Deserialize<OpeningRequest>(line);
                if(q.dm<1||q.dm>10||q.tactic!="auto"&&q.tactic!="magic"||q.shown.Length<1||q.coins<0||q.ranks.Length!=12)throw new InvalidDataException("opening options");
                var s=new State{slots=new string[0],items=new string[0],difficulty=q.dm,clearedLevel=q.dm-1,traits=q.ranks,
                    skull="Skul",chapter="HardmodeCastle",hp=100+5*q.ranks[5],maxHp=100+5*q.ranks[5],darkQuartz=q.coins,
                    tech=q.supplies?new[]{"SkullManufacturingMachine","SuppliesManufacturingMachine"}:new[]{"SkullManufacturingMachine"}};
                style=q.tactic;var r=new Rotation();r.seen.AddRange(q.shown);
                PlanHeads(s,r);
                var rows=new List<object>();
                var choices=offers.Values.OrderByDescending(m=>m.value).ToArray();
                foreach(Bid b in choices){
                    string[] pair=b.action.Substring(5).Split(new[]{" + "},StringSplitOptions.None);
                    var record=new List<float>{Array.IndexOf(q.shown,pair[0]),Array.IndexOf(q.shown,pair[1]),b.value};
                    foreach(string term in b.extra.Split(new[]{" / "},StringSplitOptions.None)){
                        record.Add(float.Parse(term.Substring(term.LastIndexOf(' ')+1),CultureInfo.InvariantCulture));
                    }
                    rows.Add(record);
                }
                int n=q.shown.Length;
                bool together=BuySecond(s,true)&&n>1;
                if(rows.Count!=(together?n*(n-1)/2:n)||choices[0].action!="pair "+r.first+" + "+r.next||
                    (together?(r.next==r.first||r.next=="Skul"):r.next!="Skul"))throw new InvalidDataException("pairing");
                Console.WriteLine(loader.Serialize(new{id=q.id,cost=choices[0].price,head=r.first,next=r.next,rows=rows}));
            }
        }
    }
    class OpeningCheck{static void Main(string[] args){Pilot.CompareOpenings(args);}}
#pragma warning restore 0649
}
