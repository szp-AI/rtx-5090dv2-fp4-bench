// Compare the same synthetic 160 x 256 tile with signed and unsigned INT8 MMA.
// Neither this source nor its caller implements a mining protocol.
using u=unsigned;
using X=uint4;
using Y=uint2;
__device__ __forceinline__ u diff(u a,u b){
    return (a+0x80808080u-b)^0x80808080u;
}
__device__ __forceinline__ X plus(X a,X b){
    return make_uint4(a.x+b.x,a.y+b.y,a.z+b.z,a.w+b.w);
}
__device__ __forceinline__ Y plus(Y a,Y b){
    return make_uint2(a.x+b.x,a.y+b.y);
}
__device__ __forceinline__ X minus8(X a,X b){
    return make_uint4(diff(a.x,b.x),diff(a.y,b.y),diff(a.z,b.z),diff(a.w,b.w));
}
__device__ __forceinline__ Y minus8(Y a,Y b){
    return make_uint2(diff(a.x,b.x),diff(a.y,b.y));
}
__device__ __forceinline__ X minus32(X a,X b){
    return make_uint4(a.x-b.x,a.y-b.y,a.z-b.z,a.w-b.w);
}
#define OP84(name,form) \
__device__ __forceinline__ void name(X &v,X a,Y b){ \
    asm volatile("mma.sync.aligned.m16n8k32.row.col.s32." form ".s32 " \
      "{%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};" \
        : "+r"(v.x),"+r"(v.y),"+r"(v.z),"+r"(v.w) \
        : "r"(a.x),"r"(a.y),"r"(a.z),"r"(a.w),"r"(b.x),"r"(b.y)); \
}
OP84(uu,"u8.u8")
OP84(us,"u8.s8")
OP84(su,"s8.u8")

__device__ __forceinline__ X combine(const X (&s)[5],u j){return s[j];}
__device__ __forceinline__ X get(const X (&s)[TERMCOUNT][5],u i,u j){
#if SEVEN
    if(i==0)return plus(plus(s[0][j],s[3][j]),minus32(s[6][j],s[4][j]));
    if(i==1)return plus(s[2][j],s[4][j]);
    if(i==2)return plus(s[1][j],s[3][j]);
    return plus(minus32(s[0][j],s[1][j]),plus(s[2][j],s[5][j]));
#else
    return combine(s[i],j);
#endif
}
extern "C" __global__ __launch_bounds__(256,1) void panel(
    const Y *__restrict__ A,const X *__restrict__ B,
    u *__restrict__ output,u steps){
    if(blockDim.x!=256 || gridDim.x!=340 || blockDim.y!=1 || blockDim.z!=1 ||
        gridDim.y!=1 || gridDim.z!=1 || steps==0 || steps>512)return;
    const u tid=threadIdx.x,l=tid%32u,warp=tid/32u,tile=blockIdx.x/2u;
    const u wr=blockIdx.x%2u,wc=warp/2u,half=warp%2u;
    const u row0=wr*80u,col0=wc*64u+half*16u;
    A+=((tile/10u)*2u+wr)*steps*4u*10u*32u+l;
    B+=((tile%10u)*4u+wc)*steps*4u*4u*32u+half*32u+l;
    X sums[TERMCOUNT][5]={};
    __shared__ u history[16*256];
    #pragma unroll 1
    for(u k=0;k<steps;k++){
        #pragma unroll 2
        for(u q=0;q<2;q++){
            const Y *a=A+(k*4u+q)*320u;
            const X *b=B+(k*4u+q)*128u;
            const X x0=b[0],x1=b[256],x2=b[64],x3=b[320];
            #pragma unroll
            for(u j=0;j<5;j++){
                const Y *c=a+j*32u;
                const Y y0=c[0],y1=c[160],y2=c[640],y3=c[800];
                BODY84
            }
        }
        u low=0,high=0;
        #pragma unroll
        for(u i=0;i<4;i++){
            #pragma unroll
            for(u j=0;j<5;j++){
                X v=get(sums,i,j);
                low^=v.x^v.z;
                high^=v.y^v.w;
            }
        }
        u cross=__shfl_xor_sync(0xffffffffu,(l&4u)?low:high,4);
        u fold=((l&4u)?high:low)^cross;
        u slot=(k&15u)*256u+tid;
        u old=k<16?0u:history[slot];
        history[slot]=((old<<13)|(old>>19))^fold;
    }
    __syncthreads();
    output+=tile*(40960u+4096u);
    if(!half){
        const u lane=((l&3u)*2u+((l>>2)&1u))*4u+l/8u;
        u *dst=output+40960u+(wr*4u+wc)*32u+lane;
        #pragma unroll
        for(u k=0;k<16;k++){
            u slot=k*256u+tid;
            dst[k*256u]=k<steps?(history[slot]^history[slot+32]):0u;
        }
    }
    #pragma unroll
    for(u i=0;i<4;i++){
        #pragma unroll
        for(u j=0;j<5;j++){
            X v=get(sums,i,j);
            u y=row0+(i&1u)*40u+j*8u+2u*(l&3u);
            u x=col0+(i/2u)*32u+l/4u;
            output[256u*y+x]=v.x;
            output[256u*(y+1u)+x]=v.y;
            output[256u*y+x+8u]=v.z;
            output[256u*(y+1u)+x+8u]=v.w;
        }
    }
}
