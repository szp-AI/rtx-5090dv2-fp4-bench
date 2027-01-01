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

extern "C" __global__ __launch_bounds__(128) void orbit(
    const Q *__restrict__ panels, const u *__restrict__ desc,
    float *__restrict__ out, unsigned n){
    if((blockDim.x!=64 && blockDim.x!=128) || gridDim.x>1360 || gridDim.x*blockDim.x!=87040u ||
       blockDim.y!=1 || blockDim.z!=1 || gridDim.y!=1 || gridDim.z!=1 || (n!=1 && n!=32768))return;
    const u first=blockIdx.x*blockDim.x;
    if(first<43520u){
        float d[12][4]={};
        {
        const u cta=blockIdx.x, tid=threadIdx.x;
        const u z=(cta*blockDim.x+tid)/32-0, l=tid%32;
        const u ip0=z/8*3+(z/4)%2, ir0=z/2%2*3, ic0=z%2*4;
        const u s0=desc[ip0*9+8];
        const u m00=desc[ip0*9+ir0+0];
        const Q a00=panels[ip0*1536+(ir0+0)*32+l];
        const u m01=desc[ip0*9+ir0+1];
        const Q a01=panels[ip0*1536+(ir0+1)*32+l];
        const u m02=desc[ip0*9+ir0+2];
        const Q a02=panels[ip0*1536+(ir0+2)*32+l];
        const Q b00=panels[ip0*1536+(8+ic0+0)*32+l];
        const Q b01=panels[ip0*1536+(8+ic0+1)*32+l];
        const Q b02=panels[ip0*1536+(8+ic0+2)*32+l];
        const Q b03=panels[ip0*1536+(8+ic0+3)*32+l];
        u dup01; asm volatile("prmt.b32 %0,%1,%1,0x7654;" : "=r"(dup01) : "r"(s0));
        u dup02; asm volatile("prmt.b32 %0,%1,%1,0x7250;" : "=r"(dup02) : "r"(s0));
        if(n==1){
            op(d[0],a00,b00,m00,s0,s0);
            op(d[1],a01,b00,m01,dup01,s0);
            op(d[2],a02,b00,m02,dup02,s0);
            op(d[3],a00,b01,m00,s0,s0);
            op(d[4],a01,b01,m01,dup01,s0);
            op(d[5],a02,b01,m02,dup02,s0);
            op(d[6],a00,b02,m00,s0,s0);
            op(d[7],a01,b02,m01,dup01,s0);
            op(d[8],a02,b02,m02,dup02,s0);
            op(d[9],a00,b03,m00,s0,s0);
            op(d[10],a01,b03,m01,dup01,s0);
            op(d[11],a02,b03,m02,dup02,s0);
            op(d[0],a00,b00,m00,s0,s0);
            op(d[1],a01,b00,m01,dup01,s0);
            op(d[2],a02,b00,m02,dup02,s0);
            op(d[3],a00,b01,m00,s0,s0);
            op(d[4],a01,b01,m01,dup01,s0);
            op(d[5],a02,b01,m02,dup02,s0);
            op(d[6],a00,b02,m00,s0,s0);
            op(d[7],a01,b02,m01,dup01,s0);
            op(d[8],a02,b02,m02,dup02,s0);
            op(d[9],a00,b03,m00,s0,s0);
            op(d[10],a01,b03,m01,dup01,s0);
            op(d[11],a02,b03,m02,dup02,s0);
        }else{
            #pragma unroll 64
            for(u k=0;k<65536;++k){
                op(d[0],a00,b00,m00,s0,s0);
                op(d[1],a01,b00,m01,dup01,s0);
                op(d[2],a02,b00,m02,dup02,s0);
                op(d[3],a00,b01,m00,s0,s0);
                op(d[4],a01,b01,m01,dup01,s0);
                op(d[5],a02,b01,m02,dup02,s0);
                op(d[6],a00,b02,m00,s0,s0);
                op(d[7],a01,b02,m01,dup01,s0);
                op(d[8],a02,b02,m02,dup02,s0);
                op(d[9],a00,b03,m00,s0,s0);
                op(d[10],a01,b03,m01,dup01,s0);
                op(d[11],a02,b03,m02,dup02,s0);
            }
        }
        }
        u cta,tid;
        asm volatile("mov.u32 %0, %%ctaid.x; mov.u32 %1, %%tid.x;" : "=r"(cta), "=r"(tid));
        const u z=(cta*blockDim.x+tid)/32-0, l=tid%32;
        const u op0=z/8*3+(z/4)%2, or0=z/2%2*3, oc0=z%2*4;
        {
            const u row=(or0+0)*16+l/4, col=(oc0+0)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[0][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+0)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[1][x];
        }
        {
            const u row=(or0+2)*16+l/4, col=(oc0+0)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[2][x];
        }
        {
            const u row=(or0+0)*16+l/4, col=(oc0+1)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[3][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+1)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[4][x];
        }
        {
            const u row=(or0+2)*16+l/4, col=(oc0+1)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[5][x];
        }
        {
            const u row=(or0+0)*16+l/4, col=(oc0+2)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[6][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+2)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[7][x];
        }
        {
            const u row=(or0+2)*16+l/4, col=(oc0+2)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[8][x];
        }
        {
            const u row=(or0+0)*16+l/4, col=(oc0+3)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[9][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+3)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[10][x];
        }
        {
            const u row=(or0+2)*16+l/4, col=(oc0+3)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[11][x];
        }
    }else if(first<54400u){
        float d[12][4]={};
        {
        const u cta=blockIdx.x, tid=threadIdx.x;
        const u z=(cta*blockDim.x+tid)/32-1360, l=tid%32;
        const u ip0=z/2*3+z%2, ir0=6, ic0=0;
        const u s0=desc[ip0*9+8];
        const u m00=desc[ip0*9+ir0+0];
        const Q a00=panels[ip0*1536+(ir0+0)*32+l];
        const u m01=desc[ip0*9+ir0+1];
        const Q a01=panels[ip0*1536+(ir0+1)*32+l];
        const Q b00=panels[ip0*1536+(8+ic0+0)*32+l];
        const Q b01=panels[ip0*1536+(8+ic0+1)*32+l];
        const Q b02=panels[ip0*1536+(8+ic0+2)*32+l];
        const Q b03=panels[ip0*1536+(8+ic0+3)*32+l];
        const Q b04=panels[ip0*1536+(8+ic0+4)*32+l];
        const Q b05=panels[ip0*1536+(8+ic0+5)*32+l];
        u dup01; asm volatile("prmt.b32 %0,%1,%1,0x7654;" : "=r"(dup01) : "r"(s0));
        if(n==1){
            op(d[0],a00,b00,m00,s0,s0);
            op(d[1],a01,b00,m01,dup01,s0);
            op(d[2],a00,b01,m00,s0,s0);
            op(d[3],a01,b01,m01,dup01,s0);
            op(d[4],a00,b02,m00,s0,s0);
            op(d[5],a01,b02,m01,dup01,s0);
            op(d[6],a00,b03,m00,s0,s0);
            op(d[7],a01,b03,m01,dup01,s0);
            op(d[8],a00,b04,m00,s0,s0);
            op(d[9],a01,b04,m01,dup01,s0);
            op(d[10],a00,b05,m00,s0,s0);
            op(d[11],a01,b05,m01,dup01,s0);
            op(d[0],a00,b00,m00,s0,s0);
            op(d[1],a01,b00,m01,dup01,s0);
            op(d[2],a00,b01,m00,s0,s0);
            op(d[3],a01,b01,m01,dup01,s0);
            op(d[4],a00,b02,m00,s0,s0);
            op(d[5],a01,b02,m01,dup01,s0);
            op(d[6],a00,b03,m00,s0,s0);
            op(d[7],a01,b03,m01,dup01,s0);
            op(d[8],a00,b04,m00,s0,s0);
            op(d[9],a01,b04,m01,dup01,s0);
            op(d[10],a00,b05,m00,s0,s0);
            op(d[11],a01,b05,m01,dup01,s0);
        }else{
            #pragma unroll 64
            for(u k=0;k<65536;++k){
                op(d[0],a00,b00,m00,s0,s0);
                op(d[1],a01,b00,m01,dup01,s0);
                op(d[2],a00,b01,m00,s0,s0);
                op(d[3],a01,b01,m01,dup01,s0);
                op(d[4],a00,b02,m00,s0,s0);
                op(d[5],a01,b02,m01,dup01,s0);
                op(d[6],a00,b03,m00,s0,s0);
                op(d[7],a01,b03,m01,dup01,s0);
                op(d[8],a00,b04,m00,s0,s0);
                op(d[9],a01,b04,m01,dup01,s0);
                op(d[10],a00,b05,m00,s0,s0);
                op(d[11],a01,b05,m01,dup01,s0);
            }
        }
        }
        u cta,tid;
        asm volatile("mov.u32 %0, %%ctaid.x; mov.u32 %1, %%tid.x;" : "=r"(cta), "=r"(tid));
        const u z=(cta*blockDim.x+tid)/32-1360, l=tid%32;
        const u op0=z/2*3+z%2, or0=6, oc0=0;
        {
            const u row=(or0+0)*16+l/4, col=(oc0+0)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[0][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+0)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[1][x];
        }
        {
            const u row=(or0+0)*16+l/4, col=(oc0+1)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[2][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+1)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[3][x];
        }
        {
            const u row=(or0+0)*16+l/4, col=(oc0+2)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[4][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+2)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[5][x];
        }
        {
            const u row=(or0+0)*16+l/4, col=(oc0+3)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[6][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+3)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[7][x];
        }
        {
            const u row=(or0+0)*16+l/4, col=(oc0+4)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[8][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+4)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[9][x];
        }
        {
            const u row=(or0+0)*16+l/4, col=(oc0+5)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[10][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+5)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[11][x];
        }
    }else if(first<65280u){
        float d[12][4]={};
        {
        const u cta=blockIdx.x, tid=threadIdx.x;
        const u z=(cta*blockDim.x+tid)/32-1700, l=tid%32;
        const u ip0=z/2*3+2, ir0=z%2*4, ic0=5;
        const u s0=desc[ip0*9+8];
        const u m00=desc[ip0*9+ir0+0];
        const Q a00=panels[ip0*1536+(ir0+0)*32+l];
        const u m01=desc[ip0*9+ir0+1];
        const Q a01=panels[ip0*1536+(ir0+1)*32+l];
        const u m02=desc[ip0*9+ir0+2];
        const Q a02=panels[ip0*1536+(ir0+2)*32+l];
        const u m03=desc[ip0*9+ir0+3];
        const Q a03=panels[ip0*1536+(ir0+3)*32+l];
        const Q b00=panels[ip0*1536+(8+ic0+0)*32+l];
        const Q b01=panels[ip0*1536+(8+ic0+1)*32+l];
        const Q b02=panels[ip0*1536+(8+ic0+2)*32+l];
        u dup01; asm volatile("prmt.b32 %0,%1,%1,0x7654;" : "=r"(dup01) : "r"(s0));
        u dup02; asm volatile("prmt.b32 %0,%1,%1,0x7250;" : "=r"(dup02) : "r"(s0));
        u dup03; asm volatile("prmt.b32 %0,%1,%1,0x3610;" : "=r"(dup03) : "r"(s0));
        if(n==1){
            op(d[0],a00,b00,m00,s0,s0);
            op(d[1],a01,b00,m01,dup01,s0);
            op(d[2],a02,b00,m02,dup02,s0);
            op(d[3],a03,b00,m03,dup03,s0);
            op(d[4],a00,b01,m00,s0,s0);
            op(d[5],a01,b01,m01,dup01,s0);
            op(d[6],a02,b01,m02,dup02,s0);
            op(d[7],a03,b01,m03,dup03,s0);
            op(d[8],a00,b02,m00,s0,s0);
            op(d[9],a01,b02,m01,dup01,s0);
            op(d[10],a02,b02,m02,dup02,s0);
            op(d[11],a03,b02,m03,dup03,s0);
            op(d[0],a00,b00,m00,s0,s0);
            op(d[1],a01,b00,m01,dup01,s0);
            op(d[2],a02,b00,m02,dup02,s0);
            op(d[3],a03,b00,m03,dup03,s0);
            op(d[4],a00,b01,m00,s0,s0);
            op(d[5],a01,b01,m01,dup01,s0);
            op(d[6],a02,b01,m02,dup02,s0);
            op(d[7],a03,b01,m03,dup03,s0);
            op(d[8],a00,b02,m00,s0,s0);
            op(d[9],a01,b02,m01,dup01,s0);
            op(d[10],a02,b02,m02,dup02,s0);
            op(d[11],a03,b02,m03,dup03,s0);
        }else{
            #pragma unroll 64
            for(u k=0;k<65536;++k){
                op(d[0],a00,b00,m00,s0,s0);
                op(d[1],a01,b00,m01,dup01,s0);
                op(d[2],a02,b00,m02,dup02,s0);
                op(d[3],a03,b00,m03,dup03,s0);
                op(d[4],a00,b01,m00,s0,s0);
                op(d[5],a01,b01,m01,dup01,s0);
                op(d[6],a02,b01,m02,dup02,s0);
                op(d[7],a03,b01,m03,dup03,s0);
                op(d[8],a00,b02,m00,s0,s0);
                op(d[9],a01,b02,m01,dup01,s0);
                op(d[10],a02,b02,m02,dup02,s0);
                op(d[11],a03,b02,m03,dup03,s0);
            }
        }
        }
        u cta,tid;
        asm volatile("mov.u32 %0, %%ctaid.x; mov.u32 %1, %%tid.x;" : "=r"(cta), "=r"(tid));
        const u z=(cta*blockDim.x+tid)/32-1700, l=tid%32;
        const u op0=z/2*3+2, or0=z%2*4, oc0=5;
        {
            const u row=(or0+0)*16+l/4, col=(oc0+0)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[0][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+0)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[1][x];
        }
        {
            const u row=(or0+2)*16+l/4, col=(oc0+0)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[2][x];
        }
        {
            const u row=(or0+3)*16+l/4, col=(oc0+0)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[3][x];
        }
        {
            const u row=(or0+0)*16+l/4, col=(oc0+1)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[4][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+1)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[5][x];
        }
        {
            const u row=(or0+2)*16+l/4, col=(oc0+1)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[6][x];
        }
        {
            const u row=(or0+3)*16+l/4, col=(oc0+1)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[7][x];
        }
        {
            const u row=(or0+0)*16+l/4, col=(oc0+2)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[8][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+2)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[9][x];
        }
        {
            const u row=(or0+2)*16+l/4, col=(oc0+2)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[10][x];
        }
        {
            const u row=(or0+3)*16+l/4, col=(oc0+2)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[11][x];
        }
    }else {
        float d[12][4]={};
        {
        const u cta=blockIdx.x, tid=threadIdx.x;
        const u z=(cta*blockDim.x+tid)/32-2040, l=tid%32;
        const u ip0=z/4*3+2, ir0=z%4*2, ic0=0;
        const u ip1=z/4*3+z/2%2, ir1=6+z%2, ic1=6;
        const u s0=desc[ip0*9+8];
        const u m00=desc[ip0*9+ir0+0];
        const Q a00=panels[ip0*1536+(ir0+0)*32+l];
        const u m01=desc[ip0*9+ir0+1];
        const Q a01=panels[ip0*1536+(ir0+1)*32+l];
        const Q b00=panels[ip0*1536+(8+ic0+0)*32+l];
        const Q b01=panels[ip0*1536+(8+ic0+1)*32+l];
        const Q b02=panels[ip0*1536+(8+ic0+2)*32+l];
        const Q b03=panels[ip0*1536+(8+ic0+3)*32+l];
        const Q b04=panels[ip0*1536+(8+ic0+4)*32+l];
        u dup01; asm volatile("prmt.b32 %0,%1,%1,0x7654;" : "=r"(dup01) : "r"(s0));
        const u s1=desc[ip1*9+8];
        const u m10=desc[ip1*9+ir1+0];
        const Q a10=panels[ip1*1536+(ir1+0)*32+l];
        const Q b10=panels[ip1*1536+(8+ic1+0)*32+l];
        const Q b11=panels[ip1*1536+(8+ic1+1)*32+l];
        if(n==1){
            op(d[0],a00,b00,m00,s0,s0);
            op(d[1],a10,b10,m10,s1,s1);
            op(d[2],a01,b00,m01,dup01,s0);
            op(d[3],a00,b01,m00,s0,s0);
            op(d[4],a10,b11,m10,s1,s1);
            op(d[5],a01,b01,m01,dup01,s0);
            op(d[6],a00,b02,m00,s0,s0);
            op(d[7],a01,b02,m01,dup01,s0);
            op(d[8],a00,b03,m00,s0,s0);
            op(d[9],a01,b03,m01,dup01,s0);
            op(d[10],a00,b04,m00,s0,s0);
            op(d[11],a01,b04,m01,dup01,s0);
            op(d[0],a00,b00,m00,s0,s0);
            op(d[1],a10,b10,m10,s1,s1);
            op(d[2],a01,b00,m01,dup01,s0);
            op(d[3],a00,b01,m00,s0,s0);
            op(d[4],a10,b11,m10,s1,s1);
            op(d[5],a01,b01,m01,dup01,s0);
            op(d[6],a00,b02,m00,s0,s0);
            op(d[7],a01,b02,m01,dup01,s0);
            op(d[8],a00,b03,m00,s0,s0);
            op(d[9],a01,b03,m01,dup01,s0);
            op(d[10],a00,b04,m00,s0,s0);
            op(d[11],a01,b04,m01,dup01,s0);
        }else{
            #pragma unroll 64
            for(u k=0;k<65536;++k){
                op(d[0],a00,b00,m00,s0,s0);
                op(d[1],a10,b10,m10,s1,s1);
                op(d[2],a01,b00,m01,dup01,s0);
                op(d[3],a00,b01,m00,s0,s0);
                op(d[4],a10,b11,m10,s1,s1);
                op(d[5],a01,b01,m01,dup01,s0);
                op(d[6],a00,b02,m00,s0,s0);
                op(d[7],a01,b02,m01,dup01,s0);
                op(d[8],a00,b03,m00,s0,s0);
                op(d[9],a01,b03,m01,dup01,s0);
                op(d[10],a00,b04,m00,s0,s0);
                op(d[11],a01,b04,m01,dup01,s0);
            }
        }
        }
        u cta,tid;
        asm volatile("mov.u32 %0, %%ctaid.x; mov.u32 %1, %%tid.x;" : "=r"(cta), "=r"(tid));
        const u z=(cta*blockDim.x+tid)/32-2040, l=tid%32;
        const u op0=z/4*3+2, or0=z%4*2, oc0=0;
        const u op1=z/4*3+z/2%2, or1=6+z%2, oc1=6;
        {
            const u row=(or0+0)*16+l/4, col=(oc0+0)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[0][x];
        }
        {
            const u row=(or1+0)*16+l/4, col=(oc1+0)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op1*8192+(row+8*(x/2))*64+col+x%2]=d[1][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+0)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[2][x];
        }
        {
            const u row=(or0+0)*16+l/4, col=(oc0+1)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[3][x];
        }
        {
            const u row=(or1+0)*16+l/4, col=(oc1+1)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op1*8192+(row+8*(x/2))*64+col+x%2]=d[4][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+1)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[5][x];
        }
        {
            const u row=(or0+0)*16+l/4, col=(oc0+2)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[6][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+2)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[7][x];
        }
        {
            const u row=(or0+0)*16+l/4, col=(oc0+3)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[8][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+3)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[9][x];
        }
        {
            const u row=(or0+0)*16+l/4, col=(oc0+4)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[10][x];
        }
        {
            const u row=(or0+1)*16+l/4, col=(oc0+4)*8+2*(l%4);
            #pragma unroll
            for(u x=0;x<4;++x)out[op0*8192+(row+8*(x/2))*64+col+x%2]=d[11][x];
        }
    }
}
