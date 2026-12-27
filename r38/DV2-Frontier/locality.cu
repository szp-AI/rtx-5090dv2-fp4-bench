// Synthetic warp-local matrix work. Global warp index, panels and outputs do
// not depend on the CTA partition. No shared scratch or cross-warp barriers.
using u=unsigned;
using Q=uint4;
#if SPARSE
using T=float;
__device__ __forceinline__ void issue(T *v, Q a, Q b, u mask, u la, u lb) {
    asm volatile(
        "mma.sp::ordered_metadata.sync.aligned.m16n8k128.row.col.kind::mxf4nvf4."
        "block_scale.scale_vec::4X.f32.e2m1.e2m1.f32.ue4m3 "
        "{%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9,%10,%11},{%0,%1,%2,%3},"
        "%12,0,%13,{0,0},%14,{0,0};"
        : "+f"(v[0]), "+f"(v[1]), "+f"(v[2]), "+f"(v[3])
        : "r"(a.x),"r"(a.y),"r"(a.z),"r"(a.w),
          "r"(b.x),"r"(b.y),"r"(b.z),"r"(b.w),"r"(mask),"r"(la),"r"(lb));
}
__device__ __forceinline__ u bits(T t){return __float_as_uint(t);}
#else
using T=int;
__device__ __forceinline__ void issue(T *v, Q a, Q b, u, u, u) {
    asm volatile(
        "mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 "
        "{%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};"
        : "+r"(v[0]), "+r"(v[1]), "+r"(v[2]), "+r"(v[3])
        : "r"(a.x),"r"(a.y),"r"(a.z),"r"(a.w),"r"(b.x),"r"(b.y));
}
__device__ __forceinline__ u bits(T t){return (u)t;}
#endif
__device__ __forceinline__ void point(Q *s, u pos, u lane, u check){
    __syncwarp();
    if(lane==0){
        unsigned long long ns;
        u id;
        asm volatile("mov.u64 %0, %%globaltimer;\n\tmov.u32 %1, %%smid;"
                  : "=l"(ns),"=r"(id) :: "memory");
        s[pos]=Q{(u)ns,(u)(ns>>32),id,check};
    }
    __syncwarp();
}
extern "C" __global__ __launch_bounds__(256) void partitioned(
      const Q * __restrict__ tiles, const u * __restrict__ sc,
      T * __restrict__ out, Q * __restrict__ trace, u segments, u observe) {
    if(gridDim.y!=1 || gridDim.z!=1 || blockDim.y!=1 || blockDim.z!=1 ||
        !(blockDim.x==256 || blockDim.x==128 || blockDim.x==64 || blockDim.x==32) ||
        gridDim.x*blockDim.x!=43520 || segments>128 || segments==0 || observe>1) return;
    const u id=blockIdx.x*blockDim.x+threadIdx.x;
    const u w=id/32, l=id%32, tile=w/4;
    const u firstA=4*((w/2)%2), firstB=4*(w%2);
    tiles+=tile*2*16*32;
    sc+=tile*20;
    out+=tile*128*64;
    trace+=w*129;
    Q a[2][4],b[2][4];
    u mask[2][4],sa[2],sb[2];
    #pragma unroll
    for(int t=0;t<2;t++){
        #pragma unroll
        for(int i=0;i<4;i++){
            a[t][i]=tiles[(t*16+firstA+i)*32+l];
            b[t][i]=tiles[(t*16+8+firstB+i)*32+l];
            mask[t][i]=sc[t*10+firstA+i];
        }
        sa[t]=sc[t*10+8];sb[t]=sc[t*10+9];
    }
    T acc[4][4][4]={};
    point(trace,0,l,0);
    #pragma unroll 1
    for(u phase=0;phase<segments;phase++) {
        #pragma unroll 1
        for(int rep=0;rep<64;rep++){
            #pragma unroll
            for(int t=0;t<2;t++){
                #pragma unroll
                for(int x=0;x<4;x++){
                    #pragma unroll
                    for(int y=0;y<4;y++)
                        issue(acc[x][y],a[t][x],b[t][y],mask[t][x],sa[t],sb[t]);
                }
            }
        }
        if(observe) point(trace,phase+1,l,bits(acc[0][0][0]));
    }
    if(!observe) point(trace,segments,l,bits(acc[0][0][0]));
    #pragma unroll
    for(int i=0;i<4;i++){
        #pragma unroll
        for(int j=0;j<4;j++){
            const int r=(firstA+i)*16+l/4, c=(firstB+j)*8+2*(l%4);
            #pragma unroll
            for(int k=0;k<4;k++)out[(r+8*(k/2))*64+c+k%2]=acc[i][j][k];
        }
    }
}

