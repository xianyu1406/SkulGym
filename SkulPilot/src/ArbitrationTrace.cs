using System;
using System.Globalization;
using System.IO;
using UnityEngine;

namespace SkulGym {
    internal static partial class Pilot {
        internal static class ArbitrationTrace {
            static readonly string trial=Environment.GetEnvironmentVariable("LAB_PURSUIT_ORDER")??"";
            static StreamWriter data;
            static int current,bit,flag,actor;
            static string side,reason;
            static bool enabled,tracked;
            internal static bool RequireOpponent {get{return ConcurrentObjectives.RequireOpponent(NativeSlot.Enabled,enabled,trial=="eligible");}}
            internal static void Reset(){
                Close();
                enabled=false;tracked=false;
                if(trial=="")return;
                if((trial!="eligible"&&trial!="reference")||!Application.isBatchMode||!NativeSlot.Enabled||
                    String.IsNullOrEmpty(folder)||!Path.IsPathRooted(folder)||
                    SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Null)
                    throw new InvalidOperationException("Private supervised campaign required");
                enabled=true;
            }
            internal static void Close(){
                if(data!=null){data.Dispose();data=null;}
                tracked=false;
            }
            internal static void Frame(){
                tracked=false;
                actor=ConcurrentObjectives.Unexamined;
                reason="candidate";
            }
            internal static void Observe(State s,int index,string label){
                if(!enabled)return;
                tracked=true;current=s.frame;side=label;bit=index;flag=s.clues;
            }
            internal static void Note(string text){if(tracked)reason=text;}
            internal static void Choice(int chosen){if(tracked)actor=chosen;}
            internal static void End(State s,int key){
                if(!tracked||!enabled)return;
                if(current!=s.frame)throw new InvalidOperationException("Stale objective evidence");
                if(data==null){
                    data=new StreamWriter(new FileStream(Path.Combine(folder,"pursuit-order.tsv"),FileMode.CreateNew,
                        FileAccess.Write,FileShare.Read),new System.Text.UTF8Encoding(false),65536);
                    data.WriteLine("mode\ttick\troom\tclue\tindex\tflags\tcombat\tenemies\tselected\tcleared\treason\tbutton\tx\ty\twhy");
                }
                data.WriteLine(trial+"\t"+current+"\t"+s.room+"\t"+side+"\t"+bit+"\t"+flag+"\t"+
                    (s.combat?1:0)+"\t"+s.enemyCount+"\t"+actor+"\t"+(s.cleared?1:0)+"\t"+reason+"\t"+
                    key+"\t"+s.footX.ToString("R",CultureInfo.InvariantCulture)+"\t"+s.footY.ToString("R",CultureInfo.InvariantCulture)+
                    "\t"+(Why??"").Replace('\t',' ').Replace('\n',' ').Replace('\r',' '));
                tracked=false;
            }
        }
    }
}
