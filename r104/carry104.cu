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

// All segments use the first K128 panel. Consecutive launches share one result buffer.
extern "C" __global__ __launch_bounds__(128) void orbit(
    const Q *__restrict__ panels, const u *__restrict__ desc,
    float2 *__restrict__ out, unsigned n, unsigned resume){
    if(blockDim.x!=128 || blockDim.y!=1 || blockDim.z!=1 || gridDim.x!=510 ||
       gridDim.y!=1 || gridDim.z!=1 || (resume>1 || (n!=1 && (!n || n>32768 || (n&7)))))return;
    const int l=threadIdx.x%32, w=threadIdx.x/32, row=(w/2)*4,col=(w%2)*4;
    panels+=blockIdx.x*3*16*32; desc+=blockIdx.x*9; out+=blockIdx.x*4096;
    Q a[3][4],b[3][4]; u m[4],s=desc[8];
    #pragma unroll
    for(int j=0;j<4;j++){
        m[j]=desc[row+j];
        #pragma unroll
        for(int p=0;p<3;p++){
            a[p][j]=panels[(p*16+row+j)*32+l];
            b[p][j]=panels[(p*16+8+col+j)*32+l];
        }
    }
    float acc[16][4]={};
    if(resume){
        #pragma unroll
        for(int j=0;j<16;j++){
            int r=16*(row+j/4)+l/4,c=8*(col+j%4)+2*(l%4);
            #pragma unroll
            for(int h=0;h<2;h++){
                float2 x=out[(r+8*h)*32+(c/2)];
                acc[j][2*h]=x.x;
                acc[j][2*h+1]=x.y;
            }
        }
    }
    #pragma unroll 16
    for(int k=0;k<2*n;k++){
    op(acc[0],a[0][0],b[0][0],m[0],s,s);
    op(acc[1],a[0][0],b[0][1],m[0],s,s);
    op(acc[2],a[0][0],b[0][2],m[0],s,s);
    op(acc[3],a[0][0],b[0][3],m[0],s,s);
    op(acc[4],a[0][1],b[0][0],m[1],s,s);
    op(acc[5],a[0][1],b[0][1],m[1],s,s);
    op(acc[6],a[0][1],b[0][2],m[1],s,s);
    op(acc[7],a[0][1],b[0][3],m[1],s,s);
    op(acc[8],a[0][2],b[0][0],m[2],s,s);
    op(acc[9],a[0][2],b[0][1],m[2],s,s);
    op(acc[10],a[0][2],b[0][2],m[2],s,s);
    op(acc[11],a[0][2],b[0][3],m[2],s,s);
    op(acc[12],a[0][3],b[0][0],m[3],s,s);
    op(acc[13],a[0][3],b[0][1],m[3],s,s);
    op(acc[14],a[0][3],b[0][2],m[3],s,s);
    op(acc[15],a[0][3],b[0][3],m[3],s,s);
    }
    #pragma unroll
    for(int j=0;j<16;j++){
        int r=16*(row+j/4)+l/4,c=8*(col+j%4)+2*(l%4);
        #pragma unroll
        for(int h=0;h<2;h++)
            out[(r+8*h)*32+(c/2)]=make_float2(acc[j][2*h],acc[j][2*h+1]);
    }
}
