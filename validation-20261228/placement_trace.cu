using u = unsigned;
using Q = uint4;
__device__ __forceinline__ void op(float *d, Q a, Q b, u m, u sa, u sb) {
    asm volatile(
        "mma.sp::ordered_metadata.sync.aligned.m16n8k128.row.col.kind::mxf4nvf4."
        "block_scale.scale_vec::4X.f32.e2m1.e2m1.f32.ue8m0 "
        "{%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9,%10,%11},{%0,%1,%2,%3},"
        "%12,0,%13,{0,0},%14,{0,0};"
        : "+f"(d[0]), "+f"(d[1]), "+f"(d[2]), "+f"(d[3])
        : "r"(a.x),"r"(a.y),"r"(a.z),"r"(a.w),
          "r"(b.x),"r"(b.y),"r"(b.z),"r"(b.w),"r"(m),"r"(sa),"r"(sb));
}
__device__ __forceinline__ void qop(float *d, Q a, Q b, u m, u sa, u sb) {
    asm volatile(
        "mma.sp::ordered_metadata.sync.aligned.m16n8k64.row.col.kind::mxf8f6f4."
        "block_scale.scale_vec::1X.f32.e2m1.e2m1.f32.ue8m0 "
        "{%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9,%10,%11},{%0,%1,%2,%3},"
        "%12,0,%13,{0,0},%14,{0,0};"
        : "+f"(d[0]), "+f"(d[1]), "+f"(d[2]), "+f"(d[3])
        : "r"(a.x),"r"(a.y),"r"(a.z),"r"(a.w),
          "r"(b.x),"r"(b.y),"r"(b.z),"r"(b.w),"r"(m),"r"(sa),"r"(sb));
}


// Each tile contains 8x8 m16n8 output fragments. All warps in the CTA
// read a single panel, and each warp owns a disjoint rectangle.
extern "C" __global__ __launch_bounds__(256,6) void trace_orbit(
    const Q *__restrict__ panels, const u *__restrict__ desc,
    float *__restrict__ out, unsigned n, uint4* __restrict__ marks, unsigned control, unsigned slots){
    if(slots!=16320u || marks==nullptr || ((unsigned long long)marks&15ull)!=0 || control<4u || control>65535u || blockDim.x!=256 || blockDim.y!=1 || blockDim.z!=1 ||
       gridDim.x!=1020 || gridDim.y!=1 || gridDim.z!=1 || (n!=1 && n!=32768))return;
    if((threadIdx.x%32)==0 && (control&1u)){
        unsigned sm;
        unsigned long long g;
        asm volatile("mov.u32 %0, %%smid; mov.u64 %1, %%globaltimer;" : "=r"(sm),"=l"(g) :: "memory");
        const unsigned j=blockIdx.x*8+threadIdx.x/32+0u;
        const uint4 mark={sm,(control<<16)+j,(unsigned)g,(unsigned)(g>>32)};
        marks[j]=mark;
    }
    const int tile=blockIdx.x/2, w=threadIdx.x/32, l=threadIdx.x%32;
    const int wi=(blockIdx.x%2)*8+w;
    const int row=(wi/4)*2, col=(wi%4)*2;
    panels+=tile*3*16*32; desc+=tile*9; out+=tile*8192;
    const u s=desc[8];
    float acc[4][4]={};
        u m0=desc[row+0];
        u m1=desc[row+1];
        Q a0_0=panels[(0*16+row+0)*32+l];
        Q a0_1=panels[(0*16+row+1)*32+l];
        Q b0_0=panels[(0*16+8+col+0)*32+l];
        Q b0_1=panels[(0*16+8+col+1)*32+l];
        if(n==1){
            op(acc[0],a0_0,b0_0,m0,s,s);
            op(acc[3],a0_1,b0_1,m1,s,s);
            op(acc[2],a0_1,b0_0,m1,s,s);
            op(acc[1],a0_0,b0_1,m0,s,s);
            op(acc[0],a0_0,b0_0,m0,s,s);
            op(acc[3],a0_1,b0_1,m1,s,s);
            op(acc[2],a0_1,b0_0,m1,s,s);
            op(acc[1],a0_0,b0_1,m0,s,s);
        }else{
        #pragma unroll 64
        for(unsigned k=0;k<65536u;k++){
            op(acc[0],a0_0,b0_0,m0,s,s);
            op(acc[3],a0_1,b0_1,m1,s,s);
            op(acc[2],a0_1,b0_0,m1,s,s);
            op(acc[1],a0_0,b0_1,m0,s,s);
        }
        }

    #pragma unroll
    for(int j=0;j<4;j++){
        int r=16*(row+j/2)+l/4,c=8*(col+j%2)+2*(l%4);
        #pragma unroll
        for(int h=0;h<4;h++)out[(r+8*(h/2))*64+c+h%2]=acc[j][h];
    }
    if((threadIdx.x%32)==0 && (control&2u)){
        unsigned sm;
        unsigned long long g;
        asm volatile("mov.u32 %0, %%smid; mov.u64 %1, %%globaltimer;" : "=r"(sm),"=l"(g) :: "memory");
        const unsigned j=blockIdx.x*8+threadIdx.x/32+8160u;
        const uint4 mark={sm,(control<<16)+j,(unsigned)g,(unsigned)(g>>32)};
        marks[j]=mark;
    }
}
