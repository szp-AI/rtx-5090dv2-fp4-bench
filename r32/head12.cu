#define REGCAP 255
#define PACKED 1
// Offline synthetic 160 x 256 x K INT8 work only. No device launcher.
// Grid: (column_tiles,row_tiles,1), block: (256,1,1). No aliasing, 16-byte aligned buffers.
// Input C: basA,basB bytes [tile][10 or 16][128][16] in 0..63.
// Each uint2 index holds two 16-byte row offsets per operand, low half plus,
// high half minus. K780 special correction is 16 words, zero in the CPU benchmark.
// Input P: A and B planes [tile][steps][160 or 256][8] stored ONCE per axis.
using U=unsigned;
using L=unsigned long long;
constexpr int PAGE=3328, HIST=4096, BASE=13312, nt=256;
__device__ __forceinline__ U sa(const void* p){return (U)__cvta_generic_to_shared(p);}
__device__ __forceinline__ U rd(const U* s) {
    U x; asm volatile("ld.shared.u32 %0,[%1];":"=r"(x):"r"(sa(s)):"memory"); return x;
}
__device__ __forceinline__ void gather(const U *base,int f,U pair,U (&v)[4]){
    U addr=sa(base+512*f),p[4],m[4];
    asm volatile("ldmatrix.sync.aligned.m16n16.x2.trans.shared.b8 {%0,%1,%2,%3},[%4];"
        :"=r"(p[0]),"=r"(p[1]),"=r"(p[2]),"=r"(p[3]):"r"(addr+(pair&65535u)):"memory");
    asm volatile("ldmatrix.sync.aligned.m16n16.x2.trans.shared.b8 {%0,%1,%2,%3},[%4];"
        :"=r"(m[0]),"=r"(m[1]),"=r"(m[2]),"=r"(m[3]):"r"(addr+(pair>>16)):"memory");
    #pragma unroll
    for(int h=0;h<4;h++)v[h]=p[h]+0x40404040u-m[h];
}
__device__ __forceinline__ void expand(const U*base,U*page,uint2 ix,int s,const U*fix,int w,int l){
    #pragma unroll
    for(int q=0;q<4;q++){
        const int f=w+8*q;
        if(f<26){
            U a[4];gather(base,f,f<10?ix.x:ix.y,a);
            if(q==1 && w==1 && s<2 && blockIdx.y+1==gridDim.y && (l>>2)==7){
                a[1]-=fix[8*s+2*(l&3)];a[3]-=fix[8*s+2*(l&3)+1];
            }
            U*dst=page+128*f+8*(l>>2)+(l&3);
            dst[0]=a[0];dst[64]=a[1];dst[4]=a[2];dst[68]=a[3];
        }
    }
}
template<int q> __device__ __forceinline__ void piece(const U*base,U*page,uint2 ix,int s,const U*fix,int w,int l){
    {
        const int f=w+8*q;
        if(q<3 || w<2){
            U a[4];gather(base,f,f<10?ix.x:ix.y,a);
            if(q==1 && w==1 && s<2 && blockIdx.y+1==gridDim.y && (l>>2)==7){
                a[1]-=fix[8*s+2*(l&3)];a[3]-=fix[8*s+2*(l&3)+1];
            }
            U*dst=page+128*f+8*(l>>2)+(l&3);
            dst[0]=a[0];dst[64]=a[1];dst[4]=a[2];dst[68]=a[3];
        }
    }
}
__device__ __forceinline__ void panel(U* dst,const U* ax,const U* bx,int s,int t){
    #pragma unroll
    for(int j=0;j<4;j++){
        int u=t+256*j;
        if(u<832){
            const U* from=(u<320)?ax+1280*s+4*u:bx+2048*s+4*(u-320);
            asm volatile("cp.async.cg.shared.global [%0],[%1],16;"::"r"(sa(dst+4*u)),"l"(from):"memory");
        }
    }
    asm volatile("cp.async.commit_group;":::"memory");
}
__device__ __forceinline__ void wait_panel(){
    asm volatile("cp.async.wait_group 0;":::"memory");
}
template<int Q> __device__ __forceinline__ void dots(
 const U*a,const U*b,int r,int col,int l,U (&acc)[5][8][4]){
    U bv[6];
    #pragma unroll
    for(int j=0;j<3;j++){
        int y=(col+8*j+2*(l%4))*8+Q;
        bv[2*j]=rd(b+y);bv[2*j+1]=rd(b+y+8);
    }
    #pragma unroll
    for(int i=0;i<5;i++){
        int x=(r+i*16)*8+Q;
        U av[2]={rd(a+x),rd(a+x+64)};
        #pragma unroll
        for(int j=0;j<2+(i<2);j++){
            #pragma unroll
            for(int h=0;h<4;h++)
                asm volatile("dp4a.u32.u32 %0,%1,%2,%0;":"+r"(acc[i][j][h]):"r"(av[h/2]),"r"(bv[2*j+h%2]));
        }
    }
}
template<int I,int LO=2+(I<2),int HI=8> __device__ __forceinline__ void matrices(
 const U*a,const U*b,int r,int col,int l,U (&acc)[5][8][4]){
    int x=(r+I*16)*8;
    U a0=rd(a+x+l%4),a1=rd(a+x+64+l%4),a2=rd(a+x+l%4+4),a3=rd(a+x+64+l%4+4);
    #pragma unroll
    for(int j=LO;j<HI;j++){
        int y=(col+j*8+l/4)*8+l%4;
        U b0=rd(b+y),b1=rd(b+y+4);
        asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 "
               "{%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};"
               :"+r"(acc[I][j][0]),"+r"(acc[I][j][1]),"+r"(acc[I][j][2]),"+r"(acc[I][j][3])
               :"r"(a0),"r"(a1),"r"(a2),"r"(a3),"r"(b0),"r"(b1));
    }
}
extern "C" __global__ __maxnreg__(REGCAP)
void tile28(const U* __restrict__ A,const U* __restrict__ B,const uint2* __restrict__ pairs,
            const U* __restrict__ fix,U* __restrict__ out,U* __restrict__ history,int steps) {
    if(blockDim.x!=256 || blockDim.y!=1 || blockDim.z!=1 || gridDim.z!=1 ||
       steps<4 || steps>2048 || steps%4) return;
    const int t=threadIdx.x,w=t>>5,l=t&31,r=(w/4)*80+l/4,col=(w%4)*64;
    const L tile=L(blockIdx.y)*gridDim.x+blockIdx.x;
    U acc[5][8][4]={};
#if PACKED
    extern __shared__ __align__(16) U sm[];
    U*base=sm;
    U*stage=base+BASE;
    U*fold=history+tile*4096;
    // 10 A fragments + 16 B fragments, 128 vectors each. Single fetch per CTA.
    #pragma unroll 1
    for(int u=t;u<3328;u+=256){
        const U* from=(u<1280)? A+L(blockIdx.y)*5120+4*u : B+L(blockIdx.x)*8192+4*(u-1280);
        reinterpret_cast<uint4*>(base)[u]=*reinterpret_cast<const uint4*>(from);
    }
    __syncthreads();
    expand(base,stage,pairs[l],0,fix,w,l);
    uint2* mail=reinterpret_cast<uint2*>(stage+2*PAGE); if(w==0) mail[l]=pairs[l+32];
#else
    __shared__ U mem[2*PAGE+HIST];
    U*stage=mem;U*fold=mem+2*PAGE;
    const U* ax=A+L(blockIdx.y)*steps*1280;
    const U* bx=B+L(blockIdx.x)*steps*2048;
    panel(stage,ax,bx,0,t);
    wait_panel();
#endif
    __syncthreads();
    #pragma unroll 1
    for(int k=0;k<steps;k++){
        U* a=stage+(k&1)*PAGE;U*b=a+1280;
        U*next=stage+((k+1)&1)*PAGE;
        dots<0>(a,b,r,col,l,acc);
        matrices<0,3,5>(a,b,r,col,l,acc);
        asm volatile("bar.warp.sync 0xffffffff;":::"memory");
        uint2 cur=mail[(k&1)*32+l];
        if(w==0 && k+2<steps) mail[((k+1)&1)*32+l]=pairs[(k+2)*32+l];
        matrices<0,5,8>(a,b,r,col,l,acc);
        dots<1>(a,b,r,col,l,acc);
        matrices<1>(a,b,r,col,l,acc);
        piece<0>(base,next,cur,k+1,fix,w,l);
        dots<2>(a,b,r,col,l,acc);
        matrices<2>(a,b,r,col,l,acc);
        piece<1>(base,next,cur,k+1,fix,w,l);
        dots<3>(a,b,r,col,l,acc);
        matrices<3>(a,b,r,col,l,acc);
        piece<2>(base,next,cur,k+1,fix,w,l);
        dots<4>(a,b,r,col,l,acc);
        matrices<4>(a,b,r,col,l,acc);
        dots<5>(a,b,r,col,l,acc);
        piece<3>(base,next,cur,k+1,fix,w,l);
        dots<6>(a,b,r,col,l,acc);
        dots<7>(a,b,r,col,l,acc);
        if((k&3)==3){
            U x=0;
            #pragma unroll
            for(int i=0;i<160;i++)x^=acc[i/32][(i/4)%8][i%4];
            int offset=((k/4)&15)*256+t;
            if(k>=64){U z=fold[offset];x^=(z<<13)|(z>>19);}
            fold[offset]=x;
        }
#if !PACKED
        wait_panel();
#endif
        __syncthreads();
    }
    #pragma unroll
    for(int v=0;v<160;v++){
        int y=r+(v/32)*16+8*((v/2)%2),x=col+(v/4)%8*8+2*(l%4)+v%2;
        out[tile*40960+y*256+x]=acc[v/32][(v/4)%8][v%4];
    }
}
