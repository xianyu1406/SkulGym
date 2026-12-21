using System;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using UnityEngine;

namespace SkulGym {
    [Serializable]
    public sealed class Command {
        public string token, op;
        public int id, mask, frames, seed, difficulty, chapter, fps, start;
        public int clues, clearedThrough, wins;
        public bool history;
        public bool rookie, skipStory, contactTest;
        public int[] traits;
        public int techMask=-1;
    }
    [Serializable]
    public sealed class Response {
        public int id;
        public bool ok, ready, isolated;
        public string error, version;
        public int[] caps;
        public string[] names;
    }
    // Exactly one in-flight request. No Unity calls on the socket thread.
    internal sealed class Job {
        internal string raw, result;
        internal readonly ManualResetEvent done = new ManualResetEvent(false);
    }
    internal sealed class Channel {
        readonly TcpListener listener;
        readonly AutoResetEvent arrived = new AutoResetEvent(false);
        Job pending;
        volatile bool closed;
        public Channel(int port) {
            listener = new TcpListener(IPAddress.Loopback, port);
            listener.Start(2);
            new Thread(Serve) {IsBackground=true, Name="SkulGym loopback"}.Start();
        }
        public Job Take(int ms) {
            Job j = Interlocked.Exchange(ref pending,null);
            while(j==null && ms>0 && arrived.WaitOne(ms))
                j=Interlocked.Exchange(ref pending,null);
            return j;
        }
        void Serve(){
            while(!closed) {
                try {
                    using(var c=listener.AcceptTcpClient()){
                        c.NoDelay=true;
                        c.ReceiveTimeout=180000;
                        c.SendTimeout=5000;
                        using(NetworkStream s=c.GetStream())
                        using(var reader=new StreamReader(s,Encoding.UTF8,false,4096)){
                            var buf=new char[4096];
                            while(!closed) {
                                int n=0, ch;
                                while((ch=reader.Read())!=-1 && ch!=10 && n<buf.Length) buf[n++]=(char)ch;
                                if(ch==-1 || n==buf.Length) break;
                                var j=new Job {raw=new string(buf,0,n)};
                                Interlocked.Exchange(ref pending,j);
                                arrived.Set();
                                j.done.WaitOne();
                                j.done.Close();
                                var data=Encoding.UTF8.GetBytes(j.result+"\n");
                                s.Write(data,0,data.Length);
                            }
                        }
                    }
                } catch(Exception e) {
                    if(!(e is IOException || e is SocketException || e is ObjectDisposedException)) closed=true;
                }
            }
        }
        public void Close(){closed=true;listener.Stop();}
    }
}
