// This observer only receives the episode-frame stamp and reads the rendered
// game backbuffer after UI composition. No desktop, external windows, audio,
// engine state writes, sensor data or controller inputs are captured here.
using System;
using System.IO;
using System.Collections;
using System.Diagnostics;
using System.Globalization;
using UnityEngine;

namespace SkulGym {
    internal static class CameraStream {
        static string dir, executable, stem;
        static int request, unity, previous, nextIndex, w, h;
        static bool fault;
        static Texture2D texture;
        static byte[] image;
        static Process encoder;
        static Stream input;
        static StreamWriter log;
        static bool configured;
        static string Quote(string value){
            if(value.IndexOf('"')>=0)throw new ArgumentException("Illegal output name");
            return "\""+value+"\"";
        }
        static void Error(Exception ex){
            fault=true;
            try{
                if(!String.IsNullOrEmpty(dir)) File.AppendAllText(Path.Combine(dir,"errors.txt"),
                    "Video at "+request+" engine "+unity+" "+ex.ToString()+"\n");
            }catch{}
            UnityEngine.Debug.LogError("SkulGym capture unavailable: "+ex.Message);
        }
        internal static IEnumerator Observe() {
            dir=Environment.GetEnvironmentVariable("SKULGYM_MOVIE");
            executable=Environment.GetEnvironmentVariable("SKULGYM_ENCODER");
            configured=Directory.Exists(dir) && File.Exists(executable) &&
                Int32.TryParse(Environment.GetEnvironmentVariable("SKULGYM_FIRST"),out nextIndex);
            if(!configured)yield break;
            var eof=new WaitForEndOfFrame();
            while(configured) {
                yield return eof;
                if(request>0 && !fault){
                    try{Capture();}
                    catch(Exception ex){Error(ex);Finish();}
                }
                request=0;
            }
        }
        internal static void StartEpisode(){
            if(!configured)return;
            Finish();
            previous=0;request=0;fault=false;
            stem=Path.Combine(dir,nextIndex.ToString("D4",CultureInfo.InvariantCulture));
            nextIndex++;
        }
        internal static void Mark(int frame){
            if(!configured || fault)return;
            if(request>0){Error(new InvalidDataException("Previous presentation not received"));return;}
            unity=Time.frameCount;
            request=frame;
        }
        static void Open(){
            w=Screen.width;h=Screen.height;
            if(w<320 || h<180 || w>4096 || h>2400)throw new InvalidDataException("Invalid viewport "+w+"x"+h);
            var output=stem+".mp4";
            if(File.Exists(output))throw new IOException("Pre-existing movie");
            texture=new Texture2D(w,h,TextureFormat.RGB24,false);
            image=new byte[w*h*3];
            log=new StreamWriter(new FileStream(stem+".frames.csv",FileMode.CreateNew,FileAccess.Write,FileShare.Read));
            log.WriteLine("episode,input_unity,present_unity,width,height,peak,colours");
            var job=new ProcessStartInfo();
            job.FileName=executable;
            job.UseShellExecute=false;
            job.CreateNoWindow=true;
            job.RedirectStandardInput=true;
            job.RedirectStandardError=true;
            job.WorkingDirectory=dir;
            job.EnvironmentVariables.Remove("SKULGYM_TOKEN");
            job.EnvironmentVariables.Remove("SKULGYM_PORT");
            string scale=w==960 && h==540 ? "" : ",scale=960:540:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=area,pad=960:540:(ow-iw)/2:(oh-ih)/2";
            job.Arguments="-nostdin -hide_banner -loglevel error -nostats -n -threads 1 -thread_queue_size 2 -filter_threads 1 -f rawvideo -pixel_format rgb24 -video_size "+w+"x"+h+
             " -framerate 60 -i pipe:0 -an -vf vflip"+scale+" -c:v h264_nvenc -pix_fmt yuv420p -preset p5 -rc vbr -b:v 1500k -maxrate 1780k -bufsize 2900k -spatial-aq 1 -rc-lookahead 0 -surfaces 6 -g 60 -bf 0 -movflags +frag_keyframe+empty_moov+default_base_moof "+Quote(output);
            encoder=new Process();
            encoder.StartInfo=job;
            string errors=stem+".encoder.log";
            encoder.ErrorDataReceived+=(s,e)=>{
                if(!String.IsNullOrEmpty(e.Data))try{File.AppendAllText(errors,e.Data+"\n");}catch{}
            };
            if(!encoder.Start())throw new IOException("No encoder");
            encoder.BeginErrorReadLine();
            input=encoder.StandardInput.BaseStream;
        }
        static void Capture(){
            if(stem==null || unity!=Time.frameCount || request!=previous+1) throw new InvalidDataException("Unpaired presentation");
            if(encoder==null)Open();
            if(w!=Screen.width || h!=Screen.height)throw new InvalidDataException("Window resized");
            var target=RenderTexture.active;
            try{
                RenderTexture.active=null;
                texture.ReadPixels(new Rect(0,0,w,h),0,0,false);
                texture.GetRawTextureData<byte>().CopyTo(image);
            }finally{RenderTexture.active=target;}
            int bright=0;
            uint sig=2166136261u;
            for(int i=0;i<image.Length;i+=911) {
                bright=Math.Max(bright,(int)image[i]);
                sig=unchecked((sig^image[i])*16777619u);
            }
            input.Write(image,0,image.Length);
            log.WriteLine(request+","+unity+","+Time.frameCount+","+w+","+h+","+bright+","+sig);
            previous=request;
            if(request%120==0)log.Flush();
        }
        internal static void Finish(){
            if(input!=null) {
                try{input.Close();}catch(Exception e){Error(e);}
                input=null;
            }
            if(encoder!=null){
                try{
                    if(!encoder.WaitForExit(4000) || encoder.ExitCode!=0)
                        throw new IOException("Encoder did not finish correctly");
                    encoder.WaitForExit();
                }catch(Exception e){Error(e);}
                encoder.Dispose();encoder=null;
            }
            if(log!=null){try{log.Close();}catch(Exception e){Error(e);}log=null;}
            if(texture!=null){UnityEngine.Object.Destroy(texture);texture=null;}
            image=null;request=0;stem=null;
        }
    }
}
