// Synthetic INT8 matrix partition. Uses the R38 Frontier packed format.
// D = 0, 8, 9 or 10 fragments out of 32. MIX = 0 keeps the map but uses IMMA.
// Each path is warp uniform. The two K32 panels are accumulated consecutively.
using U = unsigned;
using Q = uint4;

__device__ __forceinline__ void mma(U *d, Q a, Q b) {
    asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 "
                 "{%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};"
        : "+r"(d[0]),"+r"(d[1]),"+r"(d[2]),"+r"(d[3])
        : "r"(a.x),"r"(a.y),"r"(a.z),"r"(a.w),"r"(b.x),"r"(b.y));
}

__device__ __forceinline__ void dot(U &d, U a, U b) {
    asm volatile("dp4a.u32.u32 %0,%1,%2,%0;" : "+r"(d) : "r"(a),"r"(b));
}

template<int H,int W,int R,int C,int SKIP,bool DOT>
__device__ __forceinline__ void tile(const Q *t, U *out, int c0, int l, int n, int r0=0) {
    // SKIP=1 skips the top left. SKIP=2/3 removes col 1 or cols 1,3 at bottom.
    auto use=[](int r,int c) {
        return !(SKIP==1 && r==0 && c==0) &&
               !(SKIP>=2 && r==H-1 && (c==1 || (SKIP==3 && c==3)));
    };
    U d[H][W][4]={};
    #pragma unroll 1
    for(int panel=0;panel<2;++panel) {
        const Q *p=t+panel*16*32;
        if constexpr(DOT) {
            U a[H][2][8], b[W][2][8];
            #pragma unroll
            for(int k=0;k<4;++k){
                #pragma unroll
                for(int r=0;r<H;++r) {
                    Q v=p[(r0+R+r)*32+4*(l/4)+k];
                    a[r][0][k]=v.x; a[r][1][k]=v.y;
                    a[r][0][4+k]=v.z; a[r][1][4+k]=v.w;
                }
                #pragma unroll
                for(int c=0;c<W;++c) {
                    #pragma unroll
                    for(int j=0;j<2;++j) {
                        Q v=p[(8+c0+C+c)*32+4*(2*(l%4)+j)+k];
                        b[c][j][k]=v.x; b[c][j][4+k]=v.y;
                    }
                }
            }
            #pragma unroll 1
            for(int it=0;it<n;++it){
                #pragma unroll
                for(int k=0;k<8;++k) {
                    #pragma unroll
                    for(int r=0;r<H;++r) {
                        #pragma unroll
                        for(int c=0;c<W;++c) if(use(r,c)) {
                            #pragma unroll
                            for(int j=0;j<4;++j)
                                dot(d[r][c][j],a[r][j/2][k],b[c][j%2][k]);
                        }
                    }
                }
            }
        } else {
            Q a[H], b[W];
            #pragma unroll
            for(int r=0;r<H;++r) a[r]=p[(r0+R+r)*32+l];
            #pragma unroll
            for(int c=0;c<W;++c) b[c]=p[(8+c0+C+c)*32+l];
            #pragma unroll 1
            for(int it=0;it<n;++it) {
                #pragma unroll
                for(int r=0;r<H;++r) {
                    #pragma unroll
                    for(int c=0;c<W;++c) if(use(r,c)) mma(d[r][c],a[r],b[c]);
                }
            }
        }
    }
    #pragma unroll
    for(int r=0;r<H;++r) {
        #pragma unroll
        for(int c=0;c<W;++c) if(use(r,c)) {
            #pragma unroll
            for(int j=0;j<4;++j)
                out[((r0+R+r)*16+l/4+8*(j/2))*64+(c0+C+c)*8+2*(l%4)+j%2]=d[r][c][j];
        }
    }
}

extern "C" __global__ __launch_bounds__(512) void orbit(
    const Q *__restrict__ t, U *__restrict__ out, int n) {
    if (blockDim.x!=512 || blockDim.y!=1 || blockDim.z!=1 ||
        gridDim.x!=170 || gridDim.y!=1 || gridDim.z!=1 || (n!=1 && n!=8192)) return;
    const int warp=threadIdx.x/32, l=threadIdx.x%32, p=warp%4, g=warp/4;
    const int m=2*blockIdx.x+p/2, c0=(p%2)*4;
    t+=m*2*16*32;
    out+=m*128*64;
    if constexpr(D==0) {
        tile<2,4,0,0,0,false>(t,out,c0,l,n,g*2);
    } else if(g==0) {
        tile<3,4,0,0,0,false>(t,out,c0,l,n);
    } else if(g==1) {
        tile<3,4,3,0,D==8?0:D-7,false>(t,out,c0,l,n);
    } else if(g==2) {
        if constexpr(D>=9) tile<3,2,5,0,1,MIX>(t,out,c0,l,n);
        else tile<2,2,6,0,0,MIX>(t,out,c0,l,n);
    } else {
        if constexpr(D==10) tile<3,2,5,2,1,MIX>(t,out,c0,l,n);
        else tile<2,2,6,2,0,MIX>(t,out,c0,l,n);
    }
}
