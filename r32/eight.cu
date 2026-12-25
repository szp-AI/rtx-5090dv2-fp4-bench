#define COHORT 0
using u = unsigned;
using Q = uint4;
__device__ __forceinline__ void op(float *d, Q a, Q b, u m, u sa, u sb) {
    asm volatile(
        "mma.sp::ordered_metadata.sync.aligned.m16n8k128.row.col.kind::mxf4nvf4."
        "block_scale.scale_vec::4X.f32.e2m1.e2m1.f32.ue4m3 "
        "{%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9,%10,%11},{%0,%1,%2,%3},"
        "%12,0,%13,{0,0},%14,{0,0};"
        : "+f"(d[0]), "+f"(d[1]), "+f"(d[2]), "+f"(d[3])
        : "r"(a.x),"r"(a.y),"r"(a.z),"r"(a.w),
          "r"(b.x),"r"(b.y),"r"(b.z),"r"(b.w),"r"(m),"r"(sa),"r"(sb));
}

// 8x8 fragments. Plain is 8 identical 1x8 strips. In the two mixed arms
// 4 warps own top strips and 4 warps own bottom 2x4 rectangles. All work counts.
template<int H> __device__ __forceinline__ void strip(
    const Q *tile,const u *desc,float *out,unsigned rounds,int row,int col,int l){
    constexpr int W=8/H;
    Q a[2][H],b[2][W]; u m[2][H],sa[2],sb[2];
    #pragma unroll
    for(int p=0;p<2;p++){
        #pragma unroll
        for(int i=0;i<H;i++){
            a[p][i]=tile[(p*16+row+i)*32+l];
            m[p][i]=desc[p*10+row+i];
        }
        #pragma unroll
        for(int j=0;j<W;j++)b[p][j]=tile[(p*16+8+col+j)*32+l];
        sa[p]=desc[p*10+8]; sb[p]=desc[p*10+9];
    }
    float d[8][4]={};
    #pragma unroll 8
    for(unsigned k=0;k<rounds;k++){
        #pragma unroll
        for(int p=0;p<2;p++){
            #pragma unroll
            for(int t=0;t<8;t++){
                constexpr int w=W;
                const int i=t/w, j=(i&1)? w-1-t%w : t%w;
                op(d[i*w+j],a[p][i],b[p][j],m[p][i],sa[p],sb[p]);
            }
        }
    }
    #pragma unroll
    for(int t=0;t<8;t++){
        const int r=16*(row+t/W)+l/4, c=8*(col+t%W)+2*(l%4);
        #pragma unroll
        for(int z=0;z<4;z++) out[(r+8*(z/2))*64+c+z%2]=d[t][z];
    }
}
extern "C" __global__ __launch_bounds__(256) void dual(
  const Q *__restrict__ tile, const u *__restrict__ desc, float *__restrict__ out, unsigned rounds){
    if(blockDim.x!=256 || blockDim.y!=1 || blockDim.z!=1 || gridDim.y!=1 ||
       gridDim.z!=1 || gridDim.x>1020 || rounds==0 || rounds>1024) return;
    const int t=threadIdx.x, physical=t/32, l=t%32;
    const int w=COHORT==2 ? (physical^((physical&4)>>1)) : physical;
    const int u0=2*(w/4)+w%2;
    tile+=blockIdx.x*1024;desc+=blockIdx.x*20;out+=blockIdx.x*8192;
    if constexpr(COHORT==0)strip<1>(tile,desc,out,rounds,w,0,l);
    else if(!(w&2))strip<1>(tile,desc,out,rounds,u0,0,l);
    else strip<2>(tile,desc,out,rounds,4+2*(u0/2),4*(u0%2),l);
}
