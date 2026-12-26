"""Equivalent save protection for high-frequency calls. Never reuse a file handle or digest.
Each invocation reads all matching file bytes and re-enumerates the directory.
"""
from __future__ import annotations
from pathlib import Path
from hashlib import sha256
import os,hashlib,fnmatch,threading,time

def native_digest(file):
    with open(file,'rb',buffering=0)as s:
        # Bounded independent reads avoid allocating a large rolling buffer for a tiny file.
        data=sha256()
        while True:
            z=s.read(65536)
            if not z:break
            data.update(z)
        return data.hexdigest()
def files(folder):
    with os.scandir(folder)as listing:
        return {entry.name:native_digest(entry.path)for entry in listing
             if fnmatch.fnmatch(entry.name,'*.dat*')and entry.is_file()}
def reference(folder):
    results={}
    for p in Path(folder).glob('*.dat*'):
        if p.is_file():
            with p.open('rb')as f:results[p.name]=hashlib.file_digest(f,'sha256').hexdigest()
    return results
class ReadEveryByte:
    def __init__(self,library,prior):
        self.library=library;self.prior=prior
        self.folder=Path.home()/'AppData/LocalLow/Southpaw Games/Skul'
        self.calls=0;self.seconds=0.;self.both=0;self.stale=False
        self.mutex=threading.Lock()
        self.full()
    def __getattr__(self,name):return getattr(self.library,name)
    def full(self):
        if self.library.profile_hashes()!=self.prior or files(self.folder)!=self.prior:
            self.stale=True
            raise RuntimeError('profile change or disagreement')
        self.both+=1
    def profile_hashes(self):
        with self.mutex:
            if self.stale:raise RuntimeError('guard disagreement')
            start=time.perf_counter();v=files(self.folder)
            if v!=self.prior:
                self.stale=True
                raise RuntimeError('profile data changed')
            self.calls+=1
            if self.calls%128==0:self.full()
            self.seconds+=time.perf_counter()-start
            return v
    def finish(self):
        with self.mutex:
            self.full()
            return dict(rechecks=self.both,requests=self.calls,seconds=self.seconds,count=len(self.prior),invalid=self.stale)
