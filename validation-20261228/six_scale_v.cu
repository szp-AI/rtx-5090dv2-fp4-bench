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

extern "C" __global__ __launch_bounds__(512) void orbit(
    const Q *__restrict__ panels, const u *__restrict__ desc,
    float *__restrict__ out, unsigned n){
    if(blockDim.x<64 || blockDim.x>512 || (blockDim.x & (blockDim.x-1u))!=0 || gridDim.x>2720 || gridDim.x*blockDim.x!=174080u || blockDim.y!=1 || blockDim.z!=1 ||
       gridDim.y!=1 || gridDim.z!=1 || (n!=1 && n!=32768))return;
    float d[6][4]={};
    {
    const unsigned g=(blockIdx.x*blockDim.x+threadIdx.x)/32, bundle=g/32,z=g%32,l=threadIdx.x%32;
    const unsigned ip0=bundle*3+z/16, ir0=(z%16)/4*2, ic0=(z%16)%4*2;
    const unsigned ip1=bundle*3+2, ir1=(z)/8*2, ic1=(z)%8*1;
    Q a0[2],b0[2]; u m0[2],s0=desc[ip0*9+8];
    m0[0]=desc[ip0*9+ir0+0]; a0[0]=panels[ip0*1536+(ir0+0)*32+l];
    m0[1]=desc[ip0*9+ir0+1]; a0[1]=panels[ip0*1536+(ir0+1)*32+l];
    b0[0]=panels[ip0*1536+(8+ic0+0)*32+l];
    b0[1]=panels[ip0*1536+(8+ic0+1)*32+l];
    Q a1[2],b1[1]; u m1[2],s1=desc[ip1*9+8];
    m1[0]=desc[ip1*9+ir1+0]; a1[0]=panels[ip1*1536+(ir1+0)*32+l];
    m1[1]=desc[ip1*9+ir1+1]; a1[1]=panels[ip1*1536+(ir1+1)*32+l];
    b1[0]=panels[ip1*1536+(8+ic1+0)*32+l];

    u dup0; asm volatile("prmt.b32 %0,%1,%1,0x7654;" : "=r"(dup0) : "r"(s0));
    u dup1; asm volatile("prmt.b32 %0,%1,%1,0x7654;" : "=r"(dup1) : "r"(s1));
    if(n==1){
            op(d[0],a0[0],b0[0],m0[0],s0,s0);
            op(d[1],a0[0],b0[1],m0[0],s0,s0);
            op(d[2],a0[1],b0[0],m0[1],dup0,s0);
            op(d[3],a0[1],b0[1],m0[1],dup0,s0);
            op(d[4],a1[0],b1[0],m1[0],s1,s1);
            op(d[5],a1[1],b1[0],m1[1],dup1,s1);
            op(d[0],a0[0],b0[0],m0[0],s0,s0);
            op(d[1],a0[0],b0[1],m0[0],s0,s0);
            op(d[2],a0[1],b0[0],m0[1],dup0,s0);
            op(d[3],a0[1],b0[1],m0[1],dup0,s0);
            op(d[4],a1[0],b1[0],m1[0],s1,s1);
            op(d[5],a1[1],b1[0],m1[1],dup1,s1);
    }else{
        #pragma unroll 64
        for(unsigned k=0;k<65536;++k){
            op(d[0],a0[0],b0[0],m0[0],s0,s0);
            op(d[1],a0[0],b0[1],m0[0],s0,s0);
            op(d[2],a0[1],b0[0],m0[1],dup0,s0);
            op(d[3],a0[1],b0[1],m0[1],dup0,s0);
            op(d[4],a1[0],b1[0],m1[0],s1,s1);
            op(d[5],a1[1],b1[0],m1[1],dup1,s1);
        }
    }
    }
    unsigned cta,tid;
    asm volatile("mov.u32 %0, %%ctaid.x; mov.u32 %1, %%tid.x;" : "=r"(cta), "=r"(tid));
    const unsigned g=(cta*blockDim.x+tid)/32, bundle=g/32,z=g%32,l=tid%32;
    const unsigned op0=bundle*3+z/16, or0=(z%16)/4*2, oc0=(z%16)%4*2;
    const unsigned op1=bundle*3+2, or1=(z)/8*2, oc1=(z)%8*1;
    {
        unsigned row=(or0+0)*16+l/4, col=(oc0+0)*8+(l%4)*2;
        #pragma unroll
        for(int k=0;k<4;k++)out[op0*8192+(row+8*(k/2))*64+col+k%2]=d[0][k];
    }
    {
        unsigned row=(or0+0)*16+l/4, col=(oc0+1)*8+(l%4)*2;
        #pragma unroll
        for(int k=0;k<4;k++)out[op0*8192+(row+8*(k/2))*64+col+k%2]=d[1][k];
    }
    {
        unsigned row=(or0+1)*16+l/4, col=(oc0+0)*8+(l%4)*2;
        #pragma unroll
        for(int k=0;k<4;k++)out[op0*8192+(row+8*(k/2))*64+col+k%2]=d[2][k];
    }
    {
        unsigned row=(or0+1)*16+l/4, col=(oc0+1)*8+(l%4)*2;
        #pragma unroll
        for(int k=0;k<4;k++)out[op0*8192+(row+8*(k/2))*64+col+k%2]=d[3][k];
    }
    {
        unsigned row=(or1+0)*16+l/4, col=(oc1+0)*8+(l%4)*2;
        #pragma unroll
        for(int k=0;k<4;k++)out[op1*8192+(row+8*(k/2))*64+col+k%2]=d[4][k];
    }
    {
        unsigned row=(or1+1)*16+l/4, col=(oc1+0)*8+(l%4)*2;
        #pragma unroll
        for(int k=0;k<4;k++)out[op1*8192+(row+8*(k/2))*64+col+k%2]=d[5][k];
    }
}
