// Non-Tensor interval control. One warp with nanosleep or one INT32 block per SM.
using u=unsigned;
using L=unsigned long long;
__device__ __forceinline__ L now(){
    L a;asm volatile("mov.u64 %0, %%globaltimer;":"=l"(a)::"memory");return a;
}
extern "C" __global__ void interval(u *out,u ns,u active){
    if(ns>50000000 || gridDim.x>170 || blockDim.x>256) return;
    L t=now();
    u i=blockIdx.x*blockDim.x+threadIdx.x;
    u x=i+37,y=i+547;
    do {
        if(active){
            #pragma unroll
            for(int k=0;k<32;k++){
                x=(x<<7 | x>>25)^y;
                y=y*1664525u+x+1013904223u;
            }
        }else{asm volatile("nanosleep.u32 512;");}
    }while(now()-t<ns);
    out[i]=x+y;
}
