// Three column strips, same 32 x 40 warp output and u8 operands as S2 m10.
using u=unsigned;
template<int J,int W> __device__ __forceinline__ void part(const u *a,const u *b,u *out,u n,int g,int t){
    u aa[4][8],bb[2*W][8],v[4][2*W]={};
    #pragma unroll
    for(int i=0;i<4;i++){
        #pragma unroll
        for(int k=0;k<8;k++)aa[i][k]=a[(i*8+g)*8+k];
    }
    #pragma unroll
    for(int j=0;j<2*W;j++){
        #pragma unroll
        for(int k=0;k<8;k++)bb[j][k]=b[(8*(J+j/2)+2*t+j%2)*8+k];
    }
    #pragma unroll 1
    for(u q=0;q<n;q++){
        #pragma unroll
        for(int k=0;k<8;k++){
            #pragma unroll
            for(int i=0;i<4;i++){
                #pragma unroll
                for(int j=0;j<2*W;j++)
                    asm volatile("dp4a.u32.u32 %0,%1,%2,%0;":"+r"(v[i][j]):"r"(aa[i][k]),"r"(bb[j][k]));
            }
        }
    }
    #pragma unroll
    for(int i=0;i<4;i++){
        #pragma unroll
        for(int j=0;j<2*W;j++)out[(8*i+g)*40+8*(J+j/2)+2*t+j%2]=v[i][j];
    }
}
extern "C" __global__ __launch_bounds__(256,2) void hetero(
 const u* __restrict__ a,const u* __restrict__ b,u* __restrict__ out,u n){
 if (blockDim.x!=256 || gridDim.x!=2720 || gridDim.y!=1 || gridDim.z!=1 ||
     blockDim.y!=1 || blockDim.z!=1 || n!=16384) return;
 const int wid=blockIdx.x*8+threadIdx.x/32,g=(threadIdx.x%32)/4,t=threadIdx.x%4;
 a+=wid*32*8;b+=wid*40*8;out+=wid*32*40;
 part<0,2>(a,b,out,n,g,t);
 part<2,2>(a,b,out,n,g,t);
 part<4,1>(a,b,out,n,g,t);
}
