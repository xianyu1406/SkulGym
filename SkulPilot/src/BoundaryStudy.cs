// Use observed boundary progress in native sessions. Detailed logging is opt-in.
using System;
using System.Globalization;
using System.IO;
using UnityEngine;
namespace SkulGym {
    internal static partial class Pilot {
        internal static class BoundaryStudy {
            static readonly string mode=Environment.GetEnvironmentVariable("LAB_ROUTE_PROBE")??"";
            static readonly BoundarySearch search=new BoundarySearch();
            static int used,advice,proposed,last,seen;
            static StreamWriter log;
            static bool enabled;
            internal static void Begin(){
                Close();search.Reset();enabled=false;last=0;
                used=advice=proposed=0;seen=-1;
                if(mode==""){enabled=NativeSlot.Enabled;return;}
                if(!NativeSlot.Enabled||!Application.isBatchMode||
                   SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Null||
                   String.IsNullOrEmpty(folder)||!Path.IsPathRooted(folder)||
                   (mode!="reference"&&mode!="both"))throw new InvalidOperationException("Native observation only");
                enabled=true;
            }
            internal static void Close(){
                if(log!=null){log.Dispose();log=null;}
            }
            internal static int Select(State s,int score){
                int hint=score<0?-1:1;
                if(!enabled)return hint;
                int held=(s.held&3)==L?-1:(s.held&3)==R?1:0;
                if(s.blocked||s.dialogue||!s.hasCollider)held=0;
                advice=hint;seen=s.frame;
                proposed=search.Choose(s.frame,s.room,s.map,hint,s.bounds[0],s.bounds[2],s.footX,
                    Math.Max(.1f,2*s.halfWidth),held,s.unityDt);
                used=mode=="reference"?hint:proposed;
                if(last!=used&&last!=0&&mode!="reference"&&search.Excluded!=0)nav.Forget();
                last=used;
                return used;
            }
            static string Q(string s){return (s??"").Replace('\t',' ').Replace('\n',' ').Replace('\r',' ');}
            static string F(float x){return x.ToString("R",CultureInfo.InvariantCulture);}
            internal static void Record(State s,int key){
                if(!enabled||mode=="")return;
                bool vote=seen==s.frame;
                if(!vote && (key&Use)==0 && (s.frame%30!=0||s.interacting==0))return;
                if(log==null){
                    log=new StreamWriter(new FileStream(Path.Combine(folder,"boundary.tsv"),FileMode.CreateNew,FileAccess.Write,FileShare.Read),
                        new System.Text.UTF8Encoding(false),65536);
                    log.WriteLine("mode\ttick\troom\tpreferred\tproposed\tused\texcluded\teffort\tx\ty\tmin\tmax\tcommand\tlastHeld\tleft\tright\tfocus\tmethod\tprompt\tpopup\twhy");
                }
                int i=s.interacting==0||s.objectIds==null?-1:Array.IndexOf(s.objectIds,s.interacting);
                bool has=s.bounds!=null&&s.bounds.Length==4;
                log.WriteLine(mode+"\t"+s.frame+"\t"+s.room+"\t"+(vote?advice:0)+"\t"+(vote?proposed:0)+"\t"+
                  (vote?used:0)+"\t"+search.Excluded+"\t"+F((float)search.Effort)+"\t"+F(s.footX)+"\t"+F(s.footY)+"\t"+
                  F(has?s.bounds[0]:0)+"\t"+F(has?s.bounds[2]:0)+"\t"+key+"\t"+s.held+"\t"+
                  (s.wallLeft?1:0)+"\t"+(s.wallRight?1:0)+"\t"+(i<0?0:s.interacting)+"\t"+
                  (i<0||s.interactionModes==null?"":Q(s.interactionModes[i]))+"\t"+
                  (i<0||s.pressHints==null?"":Q(s.pressHints[i]))+"\t"+(i>=0&&Popup(s,i)?1:0)+"\t"+Q(Why));
            }
        }
    }
}
