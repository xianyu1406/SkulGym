// Reduced movement model to test button sequences against previously observed platforms.
// No live game calls. Simulates only static landings; collision and combat must be retested in Skul.
using System;
using System.IO;
using System.Collections.Generic;
using System.Web.Script.Serialization;
namespace UnityEngine { public struct Vector2{} }
namespace SkulGym {
    public class State {
        public int room,frame,airJumpCount,facing;
        public string map,category="";
        public bool grounded,blocked,ceiling,wallLeft,wallRight,dashReady=true;
        public float footX,footY,vy,vx,bodyHeight,halfWidth;
        public float[] bounds,segments,springs,spikes,launchers;
    }
    public class Test {
        public State state;
        public float tx,ty;
        public string id;
        public float speed=5;public float[][] bids;public bool eligible,trip;public float padding=0,clearance=0;
    }
    public static class Trial {
        static JavaScriptSerializer loader=new JavaScriptSerializer();
        static void Main(string[] args) {
            foreach(var line in File.ReadLines(args[0])) {
                var run=loader.Deserialize<Test>(line);
                Play(run,args.Length>1);
            }
        }
        static void Play(Test test,bool verbose){
            var s=test.state;int dash=0,immune=0;float dashdir=0;
            Walk w=new Walk();int down=0;float x=s.footX,y=s.footY,vy=0,width=s.halfWidth,height=s.bodyHeight;
            bool on=true;int lastKey=0,face=1;
            int good=0,exposed=0;
            var memory=new PursuitCosts();
            int last=-1,since=0,changes=0;
            int[] skipped=new int[test.bids.Length];float closest=1e5f;
            var bids=test.bids;
            string hist="";
            for(int f=0;f<2200;f++){
                s.frame=f;
                s.grounded=on;s.footX=x;s.footY=y;s.vy=vy;s.dashReady=immune<=0;
                s.facing=face;
                w.Refresh(s);
                float utility=-1e5f,dist=1e5f;int target=-1;
                float exitDist=1e5f;
                foreach(var b in bids)if(b[3]>0)exitDist=Math.Min(exitDist,Math.Abs(b[0]-x)+Math.Abs(b[1]-y));
                for(int j=0;j<bids.Length;j++){
                    var a=bids[j];
                    if(skipped[j]>f)continue;
                    float raw=Math.Abs(a[0]-x)+1.5f*Math.Abs(a[1]-y),move=Math.Abs(a[0]-x)+1.35f*Math.Abs(a[1]-y);
                    float v=a[2]-Math.Min(4,.09f*raw);
                    if(a[3]==0){
                        if(memory.Defer(j,a[0],a[1],move,false))continue;
                        float after=1e5f;
                        foreach(var b in bids)if(b[3]>0)after=Math.Min(after,Math.Abs(b[0]-a[0])+Math.Abs(b[1]-a[1]));
                        float path=test.trip?w.ApproachDetour(s,a[0],a[1]):0;
                        v-=1.75f*Math.Max(0,raw+path+after-exitDist-6);
                    }
                    if(v>utility){target=j;utility=v;dist=move;}
                }
                if(target<0)continue;
                if(last!=target||dist<closest-.85f){
                    since=f;closest=dist;if(last!=target)changes++;last=target;
                }
                var aim=bids[target];bool exit=aim[3]>0;
                int patience=exit?2100:(utility<50?370:780);
                if(!exit && test.eligible)memory.Spend(target,aim[0],aim[1],dist,f,patience);
                if(f-since>patience){skipped[target]=f+(exit?280:1600);w.Forget();last=-1;continue;}
                int k=w.Go(s,aim[0],aim[1],true);
                if(verbose&&f==0){
                    var graph=(List<Walk.Hop>[])typeof(Walk).GetField("edges",System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic).GetValue(w);
                    if(graph!=null)foreach(var u in w.floors){
                        Console.WriteLine("floor {0} [{1:F2},{2:F2}] -> {3}",u.ToString(),u.l,u.r,String.Join(", ",graph[u.id].ConvertAll(e=>e.b.id+":"+e.seconds.ToString("F1"))));
                    }
                }
                if(verbose&&(k!=lastKey || f%50==0 || w.note!=hist))
                    Console.WriteLine("{0,4} {1,6:F2},{2,6:F2} {3,6:F2} {4} {5,2} {6}",f,x,y,vy,on?"+":"-",k,w.note);
                if(Math.Abs(x-test.tx)<.76 && Math.Abs(y-test.ty)<.83 && on)good++;else good=0;
                if(good>=5){Console.WriteLine("ok "+test.id+" "+f+" "+changes+" "+memory.expired);return;}
                hist=w.note;
                bool jump=(k&16)!=0&&(lastKey&16)==0;
                lastKey=k;
                if(on){vy=0;s.airJumpCount=0;}
                int d=((k&2)!=0?1:0)-((k&1)!=0?1:0);
                var under=w.Here(x,y,.15f);
                if(under!=null&&under.harm&&on)exposed++;
                if(on&&under!=null&&under.pad){vy=23.47f;on=false;jump=false;}
                if(jump){
                    if(on&&(k&8)!=0&&under!=null&&under.thin){down=9;on=false;}
                    else if(on||s.airJumpCount==0){if(!on)s.airJumpCount=1;vy=14.142f;on=false;}
                }
                if((k&32)!=0&&immune<=0){dashdir=face;dash=15;immune=50;}
                float nx=x+(dash>0?dashdir*.176f:d*test.speed/60f);
                if(d!=0)face=d;
                if(dash>0){dash--;vy=0;}
                vy=Math.Max(-25,vy-2f/3f);
                float ny=y+vy/60f;
                s.ceiling=s.wallLeft=s.wallRight=false;
                for(int i=0;i<s.segments.Length;i+=4){
                    float a=s.segments[i],b=s.segments[i+1],c=s.segments[i+2];int kind=(int)s.segments[i+3];
                    if(kind!=3||y>=b-.025f||y+height<=a+.035f)continue;
                    if(nx>x&&x+width<=c+.05f&&nx+width>c){nx=c-width;s.wallRight=true;}
                    if(nx<x&&x-width>=c-.05f&&nx-width<c){nx=c+width;s.wallLeft=true;}
                }
                if(vy>0)for(int i=0;i<s.segments.Length;i+=4){
                    if(s.segments[i+3]!=-1 || nx+width+test.padding<=s.segments[i]+.01f||nx-width-test.padding>=s.segments[i+1]-.01f)continue;
                    float c=s.segments[i+2]+test.clearance;
                    if(y+height<=c+.01f&&ny+height>=c){ny=c-height-.03f;vy=0;s.ceiling=true;}
                }
                on=false;
                if(vy<=0)foreach(var pad in w.floors){
                    if((pad.thin&&down>0)||pad.Gap(nx)>width-.035f)continue;
                    if(y>=pad.y-.03f && ny<=pad.y+.001f){ny=pad.y;on=true;}
                }
                down--;immune--;s.vx=(nx-x)*60;x=nx;y=ny;
            }
            Console.WriteLine("miss "+test.id+" "+x+" "+changes+" "+memory.expired);
        }
    }
}
