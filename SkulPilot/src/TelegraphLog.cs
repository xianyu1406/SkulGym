using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using U=UnityEngine.Object;

namespace SkulGym {
    // Optional observation log for learning motion timing from visible indicators.
    // Stores labels, positions and extents. No sprite data are copied.
    internal static class TelegraphLog {
        static readonly bool enabled=Environment.GetEnvironmentVariable("PILOT_SIGNALS")=="yes";
        static StreamWriter file;
        static readonly HashSet<int> seen=new HashSet<int>();
        public static void Close(){
            if(file!=null)file.Dispose();file=null;seen.Clear();
        }
        public static void Frame(State s,string dir){
            if(!enabled||s.frame%4!=0||s.blocked||s.enemyCount==0)return;
            bool key=false;
            for(int i=0;i<s.enemyCount;i++)if(s.enemies[i*13+7]==3||s.enemies[i*13+7]==2)key=true;
            if(!key)return;
            if(file==null)file=new StreamWriter(Path.Combine(dir,"telegraphs.txt"),false);
            foreach(var x in QueryAudit.Of<SpriteRenderer>("TelegraphLog")){
                if(!x||!x.enabled||!x.sprite||x.color.a<=.045f)continue;
                var b=x.bounds;
                if(b.size.x<.05f||b.size.y<.05f || Math.Abs(b.center.x-s.x)>11+b.extents.x || Math.Abs(b.center.y-s.y)>9+b.extents.y || b.size.x>50||b.size.y>40)continue;
                int id=x.GetInstanceID();var a=x.transform;
                if(seen.Add(id)){
                    string path="";
                    for(int i=0;i<5&&a!=null;i++,a=a.parent)path=a.name+"/"+path;
                    file.WriteLine("#"+id+" "+path);
                }
                file.WriteLine(String.Format(System.Globalization.CultureInfo.InvariantCulture,"{0} {1} {2:F2} {3:F2} {4:F2} {5:F2} {6:F2} {7}",s.frame,id,b.center.x,b.center.y,b.size.x,b.size.y,x.color.a,x.sprite.name));
            }
        }
    }
}
