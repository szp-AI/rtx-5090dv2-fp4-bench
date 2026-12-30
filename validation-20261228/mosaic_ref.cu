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
    const u first=blockIdx.x*blockDim.x;
    if(first<4080u*32u){
        float d[6][4]={};
        {
        const u cta=blockIdx.x, tid=threadIdx.x;
        const u g=(cta*blockDim.x+tid)/32, l=tid%32;
        const u ip0=g/8, ir0=g%8/2*2, ic0=g%2*3;
        const u s0=desc[9*ip0+8];
        const u m00=desc[9*ip0+ir0+0];
        const Q a00=panels[ip0*1536+(ir0+0)*32+l];
        const u m01=desc[9*ip0+ir0+1];
        const Q a01=panels[ip0*1536+(ir0+1)*32+l];
        const Q b00=panels[ip0*1536+(8+ic0+0)*32+l];
        const Q b01=panels[ip0*1536+(8+ic0+1)*32+l];
        const Q b02=panels[ip0*1536+(8+ic0+2)*32+l];
        u dup01; asm volatile("prmt.b32 %0,%1,%1,0x7654;" : "=r"(dup01) : "r"(s0));
        if(n==1){
            op(d[0],a00,b00,m00,s0,s0);
            op(d[1],a00,b01,m00,s0,s0);
            op(d[2],a00,b02,m00,s0,s0);
            op(d[3],a01,b00,m01,dup01,s0);
            op(d[4],a01,b01,m01,dup01,s0);
            op(d[5],a01,b02,m01,dup01,s0);
            op(d[0],a00,b00,m00,s0,s0);
            op(d[1],a00,b01,m00,s0,s0);
            op(d[2],a00,b02,m00,s0,s0);
            op(d[3],a01,b00,m01,dup01,s0);
            op(d[4],a01,b01,m01,dup01,s0);
            op(d[5],a01,b02,m01,dup01,s0);
        }else{
            #pragma unroll 64
            for(u k=0;k<65536;k++){
                op(d[0],a00,b00,m00,s0,s0);
                op(d[1],a00,b01,m00,s0,s0);
                op(d[2],a00,b02,m00,s0,s0);
                op(d[3],a01,b00,m01,dup01,s0);
                op(d[4],a01,b01,m01,dup01,s0);
                op(d[5],a01,b02,m01,dup01,s0);
            }
        }
        }
        u cta,tid;
        asm volatile("mov.u32 %0, %%ctaid.x; mov.u32 %1, %%tid.x;" : "=r"(cta), "=r"(tid));
        const u g=(cta*blockDim.x+tid)/32, l=tid%32;
        const u op0=g/8, or0=g%8/2*2, oc0=g%2*3;
        {
            u row=16*(or0+0)+l/4, col=8*(oc0+0)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op0*8192+(row+8*(h/2))*64+col+h%2]=d[0][h];
        }
        {
            u row=16*(or0+0)+l/4, col=8*(oc0+1)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op0*8192+(row+8*(h/2))*64+col+h%2]=d[1][h];
        }
        {
            u row=16*(or0+0)+l/4, col=8*(oc0+2)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op0*8192+(row+8*(h/2))*64+col+h%2]=d[2][h];
        }
        {
            u row=16*(or0+1)+l/4, col=8*(oc0+0)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op0*8192+(row+8*(h/2))*64+col+h%2]=d[3][h];
        }
        {
            u row=16*(or0+1)+l/4, col=8*(oc0+1)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op0*8192+(row+8*(h/2))*64+col+h%2]=d[4][h];
        }
        {
            u row=16*(or0+1)+l/4, col=8*(oc0+2)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op0*8192+(row+8*(h/2))*64+col+h%2]=d[5][h];
        }
    }else if(first<(blockDim.x<=128 ? 5100u : blockDim.x==256 ? 5096u : 5088u)*32u){
        float d[6][4]={};
        {
        const u cta=blockIdx.x, tid=threadIdx.x;
        const u g=(cta*blockDim.x+tid)/32, l=tid%32;
        const u ip0=(g-4080)/2, ir0=g%2*3, ic0=6;
        const u s0=desc[9*ip0+8];
        const u m00=desc[9*ip0+ir0+0];
        const Q a00=panels[ip0*1536+(ir0+0)*32+l];
        const u m01=desc[9*ip0+ir0+1];
        const Q a01=panels[ip0*1536+(ir0+1)*32+l];
        const u m02=desc[9*ip0+ir0+2];
        const Q a02=panels[ip0*1536+(ir0+2)*32+l];
        const Q b00=panels[ip0*1536+(8+ic0+0)*32+l];
        const Q b01=panels[ip0*1536+(8+ic0+1)*32+l];
        u dup01; asm volatile("prmt.b32 %0,%1,%1,0x7654;" : "=r"(dup01) : "r"(s0));
        u dup02; asm volatile("prmt.b32 %0,%1,%1,0x7210;" : "=r"(dup02) : "r"(s0));
        if(n==1){
            op(d[0],a00,b00,m00,s0,s0);
            op(d[1],a00,b01,m00,s0,s0);
            op(d[2],a01,b00,m01,dup01,s0);
            op(d[3],a01,b01,m01,dup01,s0);
            op(d[4],a02,b00,m02,dup02,s0);
            op(d[5],a02,b01,m02,dup02,s0);
            op(d[0],a00,b00,m00,s0,s0);
            op(d[1],a00,b01,m00,s0,s0);
            op(d[2],a01,b00,m01,dup01,s0);
            op(d[3],a01,b01,m01,dup01,s0);
            op(d[4],a02,b00,m02,dup02,s0);
            op(d[5],a02,b01,m02,dup02,s0);
        }else{
            #pragma unroll 64
            for(u k=0;k<65536;k++){
                op(d[0],a00,b00,m00,s0,s0);
                op(d[1],a00,b01,m00,s0,s0);
                op(d[2],a01,b00,m01,dup01,s0);
                op(d[3],a01,b01,m01,dup01,s0);
                op(d[4],a02,b00,m02,dup02,s0);
                op(d[5],a02,b01,m02,dup02,s0);
            }
        }
        }
        u cta,tid;
        asm volatile("mov.u32 %0, %%ctaid.x; mov.u32 %1, %%tid.x;" : "=r"(cta), "=r"(tid));
        const u g=(cta*blockDim.x+tid)/32, l=tid%32;
        const u op0=(g-4080)/2, or0=g%2*3, oc0=6;
        {
            u row=16*(or0+0)+l/4, col=8*(oc0+0)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op0*8192+(row+8*(h/2))*64+col+h%2]=d[0][h];
        }
        {
            u row=16*(or0+0)+l/4, col=8*(oc0+1)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op0*8192+(row+8*(h/2))*64+col+h%2]=d[1][h];
        }
        {
            u row=16*(or0+1)+l/4, col=8*(oc0+0)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op0*8192+(row+8*(h/2))*64+col+h%2]=d[2][h];
        }
        {
            u row=16*(or0+1)+l/4, col=8*(oc0+1)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op0*8192+(row+8*(h/2))*64+col+h%2]=d[3][h];
        }
        {
            u row=16*(or0+2)+l/4, col=8*(oc0+0)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op0*8192+(row+8*(h/2))*64+col+h%2]=d[4][h];
        }
        {
            u row=16*(or0+2)+l/4, col=8*(oc0+1)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op0*8192+(row+8*(h/2))*64+col+h%2]=d[5][h];
        }
    }else{
        float d[6][4]={};
        {
        const u cta=blockIdx.x, tid=threadIdx.x;
        const u g=(cta*blockDim.x+tid)/32, l=tid%32;
        const u pair=g<5100 ? 0u : (g-5100)/2;
        const u ip0=g<5100 ? (g-4080)/2 : 3*pair+g%2, ir0=g<5100 ? g%2*3 : 6, ic0=6;
        const u ip1=g<5100 ? (g-4080)/2 : 3*pair+2, ir1=g<5100 ? g%2*3+2 : 6+g%2, ic1=6;
        const u s0=desc[9*ip0+8];
        const u m00=desc[9*ip0+ir0+0];
        const Q a00=panels[ip0*1536+(ir0+0)*32+l];
        const u m01=desc[9*ip0+ir0+1];
        const Q a01=panels[ip0*1536+(ir0+1)*32+l];
        const Q b00=panels[ip0*1536+(8+ic0+0)*32+l];
        const Q b01=panels[ip0*1536+(8+ic0+1)*32+l];
        u dup01; asm volatile("prmt.b32 %0,%1,%1,0x7654;" : "=r"(dup01) : "r"(s0));
        const u s1=g<5100 ? s0 : desc[9*ip1+8];
        const u m10=desc[9*ip1+ir1+0];
        const Q a10=panels[ip1*1536+(ir1+0)*32+l];
        const Q b10=g<5100 ? b00 : panels[ip1*1536+(8+ic1+0)*32+l];
        const Q b11=g<5100 ? b01 : panels[ip1*1536+(8+ic1+1)*32+l];
        if(n==1){
            op(d[0],a00,b00,m00,s0,s0);
            op(d[1],a00,b01,m00,s0,s0);
            op(d[2],a01,b00,m01,dup01,s0);
            op(d[3],a01,b01,m01,dup01,s0);
            op(d[4],a10,b10,m10,s1,s1);
            op(d[5],a10,b11,m10,s1,s1);
            op(d[0],a00,b00,m00,s0,s0);
            op(d[1],a00,b01,m00,s0,s0);
            op(d[2],a01,b00,m01,dup01,s0);
            op(d[3],a01,b01,m01,dup01,s0);
            op(d[4],a10,b10,m10,s1,s1);
            op(d[5],a10,b11,m10,s1,s1);
        }else{
            #pragma unroll 64
            for(u k=0;k<65536;k++){
                op(d[0],a00,b00,m00,s0,s0);
                op(d[1],a00,b01,m00,s0,s0);
                op(d[2],a01,b00,m01,dup01,s0);
                op(d[3],a01,b01,m01,dup01,s0);
                op(d[4],a10,b10,m10,s1,s1);
                op(d[5],a10,b11,m10,s1,s1);
            }
        }
        }
        u cta,tid;
        asm volatile("mov.u32 %0, %%ctaid.x; mov.u32 %1, %%tid.x;" : "=r"(cta), "=r"(tid));
        const u g=(cta*blockDim.x+tid)/32, l=tid%32;
        const u pair=g<5100 ? 0u : (g-5100)/2;
        const u op0=g<5100 ? (g-4080)/2 : 3*pair+g%2, or0=g<5100 ? g%2*3 : 6, oc0=6;
        const u op1=g<5100 ? (g-4080)/2 : 3*pair+2, or1=g<5100 ? g%2*3+2 : 6+g%2, oc1=6;
        {
            u row=16*(or0+0)+l/4, col=8*(oc0+0)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op0*8192+(row+8*(h/2))*64+col+h%2]=d[0][h];
        }
        {
            u row=16*(or0+0)+l/4, col=8*(oc0+1)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op0*8192+(row+8*(h/2))*64+col+h%2]=d[1][h];
        }
        {
            u row=16*(or0+1)+l/4, col=8*(oc0+0)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op0*8192+(row+8*(h/2))*64+col+h%2]=d[2][h];
        }
        {
            u row=16*(or0+1)+l/4, col=8*(oc0+1)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op0*8192+(row+8*(h/2))*64+col+h%2]=d[3][h];
        }
        {
            u row=16*(or1+0)+l/4, col=8*(oc1+0)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op1*8192+(row+8*(h/2))*64+col+h%2]=d[4][h];
        }
        {
            u row=16*(or1+0)+l/4, col=8*(oc1+1)+2*(l%4);
            #pragma unroll
            for(u h=0;h<4;h++)out[op1*8192+(row+8*(h/2))*64+col+h%2]=d[5][h];
        }
    }
}
