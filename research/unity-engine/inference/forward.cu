// Development throughput bound for the fixed 64-48-24-4 forecast task.
// One block owns one observation. No reduction reordering and no frame delay.
extern "C" __global__ void forecast(const float *in,const float *w,float *out){
    unsigned t=threadIdx.x;
    unsigned row=blockIdx.x;
    __shared__ float input[64],a[48],b[24];
    input[t]=in[row*64+t];
    __syncthreads();
    if(t<48){
        float y=w[t];
        for(int j=0;j<64;j++)y=__fadd_rn(y,__fmul_rn(w[48+t*64+j],input[j]));
        a[t]=fmaxf(y,0.f);
    }
    __syncthreads();
    if(t<24){
        float y=w[3120+t];
        for(int j=0;j<48;j++)y=__fadd_rn(y,__fmul_rn(w[3144+t*48+j],a[j]));
        b[t]=fmaxf(y,0.f);
    }
    __syncthreads();
    if(t<4){
        float y=w[4296+t];
        for(int j=0;j<24;j++)y=__fadd_rn(y,__fmul_rn(w[4300+t*24+j],b[j]));
        out[row*4+t]=(float)(1.0/(1.0+exp(-(double)y)));
    }
}
