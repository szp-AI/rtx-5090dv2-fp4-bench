// Two K=128 panels per round. 4 warps cooperatively cover 128x64 unique results.
// Each panel stores 8 A and 8 B fragments of 32 lanes, plus 8 scalar metadata
// words for 8 A fragments and 2 scales. Metadata is constant within a 16x128
// tile, with a different legal pair mask for other tiles. Data are nonuniform.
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
__device__ __forceinline__ void altop(float *d, Q a, Q b, u m, u sa, u sb) {
    asm volatile(
        "mma.sp::ordered_metadata.sync.aligned.m16n8k128.row.col.kind::mxf4."
        "block_scale.scale_vec::2X.f32.e2m1.e2m1.f32.ue8m0 "
        "{%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9,%10,%11},{%0,%1,%2,%3},"
        "%12,0,%13,{0,0},%14,{0,0};"
        : "+f"(d[0]), "+f"(d[1]), "+f"(d[2]), "+f"(d[3])
        : "r"(a.x),"r"(a.y),"r"(a.z),"r"(a.w),
          "r"(b.x),"r"(b.y),"r"(b.z),"r"(b.w),"r"(m),"r"(sa),"r"(sb));
}
extern "C" __global__ __launch_bounds__(128) void dual(
    const Q *__restrict__ tile, const u *__restrict__ desc,
    float *__restrict__ out, unsigned rounds) {
    constexpr int H=2, W=16/H, COLS=8/W;
    static_assert(H*W==16 && 8%W==0 && 8%H==0 && (8/W)*(8/H)==4);
    if(blockDim.x!=128 || blockDim.y!=1 || blockDim.z!=1 || gridDim.y!=1 ||
       gridDim.z!=1 || gridDim.x!=510 || (rounds!=16384 && rounds!=32768)) return;
    int t=threadIdx.x, g=t>>5, l=t&31;
    int row=(g/COLS)*H, col=(g%COLS)*W;
    tile+=blockIdx.x*2*16*32;
    desc+=blockIdx.x*2*10;
    out+=blockIdx.x*128*64;
    Q a[2][H],b[2][W];
    u m[2][H],sa[2],sb[2];
    #pragma unroll
    for(int p=0;p<2;p++) {
        #pragma unroll
        for(int i=0;i<H;i++){
            a[p][i]=tile[(p*16+row+i)*32+l];
            m[p][i]=desc[p*10+row+i];
        }
        #pragma unroll
        for(int j=0;j<W;j++) b[p][j]=tile[(p*16+8+col+j)*32+l];
        sa[p]=desc[p*10+8]; sb[p]=desc[p*10+9];
    }
    float d[H][W][4]={};
    #pragma unroll 16
    for(unsigned k=0;k<rounds;k++) {
        op(d[0][0], a[0][0], b[0][0], m[0][0], sa[0], sb[0]);
        op(d[0][1], a[0][0], b[0][1], m[0][0], sa[0], sb[0]);
        op(d[0][2], a[0][0], b[0][2], m[0][0], sa[0], sb[0]);
        op(d[0][3], a[0][0], b[0][3], m[0][0], sa[0], sb[0]);
        op(d[0][4], a[0][0], b[0][4], m[0][0], sa[0], sb[0]);
        op(d[0][5], a[0][0], b[0][5], m[0][0], sa[0], sb[0]);
        op(d[0][6], a[0][0], b[0][6], m[0][0], sa[0], sb[0]);
        op(d[0][7], a[0][0], b[0][7], m[0][0], sa[0], sb[0]);
        op(d[1][7], a[0][1], b[0][7], m[0][1], sa[0], sb[0]);
        op(d[1][6], a[0][1], b[0][6], m[0][1], sa[0], sb[0]);
        op(d[1][5], a[0][1], b[0][5], m[0][1], sa[0], sb[0]);
        op(d[1][4], a[0][1], b[0][4], m[0][1], sa[0], sb[0]);
        op(d[1][3], a[0][1], b[0][3], m[0][1], sa[0], sb[0]);
        op(d[1][2], a[0][1], b[0][2], m[0][1], sa[0], sb[0]);
        op(d[1][1], a[0][1], b[0][1], m[0][1], sa[0], sb[0]);
        op(d[1][0], a[0][1], b[0][0], m[0][1], sa[0], sb[0]);
        altop(d[0][0], a[1][0], b[1][0], m[1][0], sa[1], sb[1]);
        altop(d[0][1], a[1][0], b[1][1], m[1][0], sa[1], sb[1]);
        altop(d[0][2], a[1][0], b[1][2], m[1][0], sa[1], sb[1]);
        altop(d[0][3], a[1][0], b[1][3], m[1][0], sa[1], sb[1]);
        altop(d[0][4], a[1][0], b[1][4], m[1][0], sa[1], sb[1]);
        altop(d[0][5], a[1][0], b[1][5], m[1][0], sa[1], sb[1]);
        altop(d[0][6], a[1][0], b[1][6], m[1][0], sa[1], sb[1]);
        altop(d[0][7], a[1][0], b[1][7], m[1][0], sa[1], sb[1]);
        altop(d[1][7], a[1][1], b[1][7], m[1][1], sa[1], sb[1]);
        altop(d[1][6], a[1][1], b[1][6], m[1][1], sa[1], sb[1]);
        altop(d[1][5], a[1][1], b[1][5], m[1][1], sa[1], sb[1]);
        altop(d[1][4], a[1][1], b[1][4], m[1][1], sa[1], sb[1]);
        altop(d[1][3], a[1][1], b[1][3], m[1][1], sa[1], sb[1]);
        altop(d[1][2], a[1][1], b[1][2], m[1][1], sa[1], sb[1]);
        altop(d[1][1], a[1][1], b[1][1], m[1][1], sa[1], sb[1]);
        altop(d[1][0], a[1][1], b[1][0], m[1][1], sa[1], sb[1]);
    }
    #pragma unroll
    for(int i=0;i<H;i++){
        #pragma unroll
        for(int j=0;j<W;j++){
            int r=16*(row+i)+l/4, c=8*(col+j)+2*(l%4);
            #pragma unroll
            for(int z=0;z<4;z++)
                out[(r+8*(z/2))*64+c+(z%2)]=d[i][j][z];
        }
    }
}

