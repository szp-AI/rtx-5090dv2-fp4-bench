// Column control. Each warp owns eight fragments from one logical column.
// Match exactly which outputs take the dot-product path in the split kernel.
template<int F>
__device__ __forceinline__ void column(const Q *t, U *out, int col, int l, int n) {
    U d[8][4]={};
    #pragma unroll 1
    for(int panel=0;panel<2;++panel) {
        const Q *p=t+panel*16*32;
        Q a[8-F];
        Q b=p[(8+col)*32+l];
        #pragma unroll
        for(int r=0;r<8-F;++r) a[r]=p[r*32+l];
        U x[F?F:1][2][8],y[2][8];
        if constexpr(F>0) {
            #pragma unroll
            for(int k=0;k<4;++k) {
                #pragma unroll
                for(int r=0;r<F;++r) {
                    Q v=p[(8-F+r)*32+4*(l/4)+k];
                    x[r][0][k]=v.x; x[r][1][k]=v.y;
                    x[r][0][4+k]=v.z; x[r][1][4+k]=v.w;
                }
                #pragma unroll
                for(int j=0;j<2;++j) {
                    Q v=p[(8+col)*32+4*(2*(l%4)+j)+k];
                    y[j][k]=v.x; y[j][4+k]=v.y;
                }
            }
        }
        #pragma unroll 1
        for(int it=0;it<n;++it) {
            #pragma unroll
            for(int k=0;k<8;++k) {
                if(k<8-F) mma(d[k],a[k],b);
                #pragma unroll
                for(int r=0;r<F;++r) {
                    #pragma unroll
                    for(int j=0;j<4;++j)
                        dot(d[8-F+r][j],x[r][j/2][k],y[j%2][k]);
                }
            }
        }
    }
    #pragma unroll
    for(int r=0;r<8;++r) {
        #pragma unroll
        for(int j=0;j<4;++j)
            out[(r*16+l/4+8*(j/2))*64+col*8+2*(l%4)+j%2]=d[r][j];
    }
}

extern "C" __global__ __launch_bounds__(512) void orbit(
    const Q *__restrict__ t, U *__restrict__ out, int n) {
    if (blockDim.x!=512 || blockDim.y!=1 || blockDim.z!=1 ||
        gridDim.x!=170 || gridDim.y!=1 || gridDim.z!=1 || (n!=1 && n!=8192)) return;
    const int warp=threadIdx.x/32, l=threadIdx.x%32, p=warp%4, g=warp/4;
    const int m=2*blockIdx.x+p/2, col=(p%2)*4+g;
    t+=m*2*16*32;
    out+=m*128*64;
    if constexpr(D==0) column<0>(t,out,col,l,n);
    else if constexpr(D==9) {
        if(g!=1) column<2>(t,out,col,l,n);
        else column<3>(t,out,col,l,n);
    } else if(D==10 && (g==1 || g==3)) column<3>(t,out,col,l,n);
    else column<2>(t,out,col,l,n);
}
