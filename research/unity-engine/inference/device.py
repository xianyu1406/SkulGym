"""Optional standalone experiment, no injection and no game in this process.
A CUDA driver and an installed NVRTC library are required. Only this directory's
kernel is compiled. No changes to the active user environment or cache.
"""
import csv,ctypes as c,importlib.util,json,os,sys,time
from pathlib import Path
import numpy as np

def check(rc):
    if rc:raise RuntimeError('CUDA or NVRTC status '+str(rc))

def bind(lib,name,*types):
    f=getattr(lib,name);f.restype=c.c_int;f.argtypes=list(types)
    return f

def compile_module(arch,target):
    src=Path(__file__).with_name('forward.cu').read_bytes()
    direct=Path(importlib.util.find_spec('torch').origin).parent/'lib'
    with os.add_dll_directory(str(direct)):
        # Preload the sibling library by absolute path. NVRTC resolves the
        # builtins by name and may not inherit the Python DLL search scope.
        builtins=c.CDLL(str(direct/'nvrtc-builtins64_130.dll'))
        rtc=c.CDLL(str(direct/'nvrtc64_130_0.dll'))
        f=c.c_void_p()
        check(rtc.nvrtcCreateProgram(c.byref(f),src,b'forward.cu',0,None,None))
        try:
            opt=(c.c_char_p*3)(('--gpu-architecture=compute_'+arch).encode(),b'--fmad=false',b'--std=c++17')
            rc=rtc.nvrtcCompileProgram(f,len(opt),opt)
            n=c.c_size_t()
            check(rtc.nvrtcGetProgramLogSize(f,c.byref(n)))
            log=c.create_string_buffer(n.value)
            check(rtc.nvrtcGetProgramLog(f,log))
            (target/'compiler.log').write_bytes(log.value)
            check(rc)
            check(rtc.nvrtcGetPTXSize(f,c.byref(n)))
            p=c.create_string_buffer(n.value)
            check(rtc.nvrtcGetPTX(f,p))
            return p
        finally:check(rtc.nvrtcDestroyProgram(c.byref(f)))

def benchmark(path,cache):
    os.environ['CUDA_CACHE_PATH']=str(cache)
    os.environ['CUDA_CACHE_MAXSIZE']=str(16*1024**2)
    api=c.WinDLL(str(Path(os.environ['WINDIR'])/'System32/nvcuda.dll'))
    ptr=c.c_void_p;u=c.c_uint;size=c.c_size_t;dp=c.c_uint64
    tic=time.perf_counter()
    check(api.cuInit(0))
    device=c.c_int()
    check(api.cuDeviceGet(c.byref(device),0))
    def attribute(k):
        v=c.c_int();check(api.cuDeviceGetAttribute(c.byref(v),k,device));return v.value
    name=c.create_string_buffer(255);check(api.cuDeviceGetName(name,len(name),device))
    arch=str(attribute(75))+str(attribute(76))
    version=c.c_int();check(api.cuDriverGetVersion(c.byref(version)))
    ptx=compile_module(arch,path)
    context=ptr();check(api.cuDevicePrimaryCtxRetain(c.byref(context),device))
    check(api.cuCtxSetCurrent(context))
    mod=ptr();check(api.cuModuleLoadData(c.byref(mod),ptx))
    fn=ptr();check(api.cuModuleGetFunction(c.byref(fn),mod,b'forecast'))
    mem=[]
    def gpu(count):
        p=dp();check(api.cuMemAlloc_v2(c.byref(p),size(count)));mem.append(p);return p
    upload=bind(api,'cuMemcpyHtoD_v2',dp,ptr,size)
    download=bind(api,'cuMemcpyDtoH_v2',ptr,dp,size)
    launch=bind(api,'cuLaunchKernel',ptr,u,u,u,u,u,u,u,ptr,c.POINTER(ptr),ptr)
    x=np.fromfile(path/'inputs.f32',dtype='<f4').reshape(-1,64)
    w=np.fromfile(path/'weights.f32',dtype='<f4')
    if w.size!=4396 or len(x)<1024 or len(x)%1024!=0:raise ValueError('arrays')
    y=np.empty((len(x),4),dtype='<f4')
    a=gpu(1024*256);b=gpu(w.nbytes);d=gpu(1024*16)
    args=(ptr*3)(*[c.addressof(p) for p in (a,b,d)])
    check(upload(b,w.ctypes.data,w.nbytes))
    def infer(n,source,sink):
        check(upload(a,source,n*256))
        check(launch(fn,n,1,1,64,1,1,0,None,args,None))
        check(download(sink,d,16*n)) # synchronous DtoH fences each individual response
    xp=x.ctypes.data;yp=y.ctypes.data
    for row in range(0,len(x),1024):infer(1024,xp+row*256,yp+row*16)
    if not np.isfinite(y).all():raise ValueError('non-finite')
    y.tofile(path/'cuda.f32')
    setup=time.perf_counter()-tic
    with (path/'device.json').open('x')as f:
        json.dump(dict(device=name.value.decode(),driver=version.value,compute=arch,setup_with_first_pass=setup),f)
    with (path/'device.tsv').open('x',newline='')as f:
        wtr=csv.writer(f,delimiter='\t')
        wtr.writerow(['n','iteration','us'])
        for n in (1,2,4,8,16,32,64,128,256,512,1024):
            for r in range(-8,80):
                addr=xp+(((r+8)*n)%len(x))*256
                start=time.perf_counter_ns()
                infer(n,addr,yp)
                span=time.perf_counter_ns()-start
                if r>=0:wtr.writerow([n,r,span/1000.])
    for p in mem:check(api.cuMemFree_v2(p))
    check(api.cuModuleUnload(mod))
    check(api.cuDevicePrimaryCtxRelease_v2(device))

if __name__=='__main__':
    benchmark(Path(sys.argv[1]),Path(sys.argv[2]))
