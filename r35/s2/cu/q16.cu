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

// Compile-only R34. Single source panel duplicated over 2*n logical K128 iterations.
// Input: plane 0 packed K128. Planes 1 and 2 preserve the same values in two K64 halves.
// Planes 1/2 require an independently verified hardware padding/metadata ABI.
extern "C" __global__ __launch_bounds__(128) void orbit(
    const Q *__restrict__ panels, const u *__restrict__ desc,
    float *__restrict__ out, unsigned n){
    if(blockDim.x!=128 || blockDim.y!=1 || blockDim.z!=1 || gridDim.x!=510 ||
       gridDim.y!=1 || gridDim.z!=1 || (n!=1 && n!=16384 && n!=32768))return;
    const int l=threadIdx.x%32, w=threadIdx.x/32, row=(w/2)*4,col=(w%2)*4;
    panels+=blockIdx.x*3*16*32; desc+=blockIdx.x*9; out+=blockIdx.x*8192;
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
    #pragma unroll 16
    for(int k=0;k<2*n;k++){
    qop(acc[0],a[1][0],b[1][0],m[0],s,s);
    qop(acc[1],a[1][0],b[1][1],m[0],s,s);
    qop(acc[2],a[1][0],b[1][2],m[0],s,s);
    qop(acc[5],a[1][1],b[1][1],m[1],s,s);
    qop(acc[6],a[1][1],b[1][2],m[1],s,s);
    qop(acc[3],a[1][0],b[1][3],m[0],s,s);
    qop(acc[4],a[1][1],b[1][0],m[1],s,s);
    qop(acc[7],a[1][1],b[1][3],m[1],s,s);
    qop(acc[8],a[1][2],b[1][0],m[2],s,s);
    qop(acc[9],a[1][2],b[1][1],m[2],s,s);
    qop(acc[10],a[1][2],b[1][2],m[2],s,s);
    qop(acc[11],a[1][2],b[1][3],m[2],s,s);
    qop(acc[12],a[1][3],b[1][0],m[3],s,s);
    qop(acc[13],a[1][3],b[1][1],m[3],s,s);
    qop(acc[14],a[1][3],b[1][2],m[3],s,s);
    qop(acc[15],a[1][3],b[1][3],m[3],s,s);
    qop(acc[0],a[2][0],b[2][0],m[0],s,s);
    qop(acc[1],a[2][0],b[2][1],m[0],s,s);
    qop(acc[2],a[2][0],b[2][2],m[0],s,s);
    qop(acc[5],a[2][1],b[2][1],m[1],s,s);
    qop(acc[6],a[2][1],b[2][2],m[1],s,s);
    qop(acc[3],a[2][0],b[2][3],m[0],s,s);
    qop(acc[4],a[2][1],b[2][0],m[1],s,s);
    qop(acc[7],a[2][1],b[2][3],m[1],s,s);
    qop(acc[8],a[2][2],b[2][0],m[2],s,s);
    qop(acc[9],a[2][2],b[2][1],m[2],s,s);
    qop(acc[10],a[2][2],b[2][2],m[2],s,s);
    qop(acc[11],a[2][2],b[2][3],m[2],s,s);
    qop(acc[12],a[2][3],b[2][0],m[3],s,s);
    qop(acc[13],a[2][3],b[2][1],m[3],s,s);
    qop(acc[14],a[2][3],b[2][2],m[3],s,s);
    qop(acc[15],a[2][3],b[2][3],m[3],s,s);
    }
    #pragma unroll
    for(int j=0;j<16;j++){
        int r=16*(row+j/4)+l/4,c=8*(col+j%4)+2*(l%4);
        #pragma unroll
        for(int h=0;h<4;h++)out[(r+8*(h/2))*64+c+h%2]=acc[j][h];
    }
}
