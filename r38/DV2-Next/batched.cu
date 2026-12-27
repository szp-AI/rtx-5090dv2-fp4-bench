// Synthetic dense cross product only. No application protocol and no external dependencies.
// The host supplies A,B basis strips [strip of 16][128][16], and [p,q,r,s] K maps.
// Each CTA makes TM x TN outputs using 8 warps. All variants use the same unsigned
// difference bias. Each lane writes four results per m16n8. No masked or partial tiles.
using u = unsigned;
constexpr int M=640, N=768, R=128, TM=TILE_M, TN=TILE_N, WROWS=ROW_GROUPS;
constexpr int STRIPS=TM/16, AM=STRIPS/WROWS, WCOLS=8/WROWS, BN=TN/WCOLS/16;
static_assert((M%TM)==0 && (N%TN)==0 && (STRIPS%WROWS)==0 && (TN%(WCOLS*16))==0);
static_assert(AM*BN*8*256==TM*TN);

struct __align__(16) V {u x,y,z,w;};
__device__ __forceinline__ V gather(const unsigned char *q) {
    V r;
    const u addr=(u)__cvta_generic_to_shared(q);
    asm volatile("ldmatrix.sync.aligned.m16n16.x2.trans.shared::cta.b8 {%0,%1,%2,%3}, [%4];"
        : "=r"(r.x),"=r"(r.y),"=r"(r.z),"=r"(r.w) : "r"(addr) : "memory");
    return r;
}
__device__ __forceinline__ V diff(const unsigned char *p,const unsigned char *q){
    V a=gather(p),b=gather(q);
    constexpr u mk=0x01010101u*64u;
    return {a.x+mk-b.x,a.y+mk-b.y,a.z+mk-b.z,a.w+mk-b.w};
}
__device__ __forceinline__ void mac(int *d,V a,u p,u q){
    asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 "
        "{%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};" :
        "+r"(d[0]),"+r"(d[1]),"+r"(d[2]),"+r"(d[3]) :
        "r"(a.x),"r"(a.y),"r"(a.z),"r"(a.w),"r"(p),"r"(q));
}
extern "C" __global__ __launch_bounds__(256,1) void basis(
    const V * __restrict__ A,const V * __restrict__ B,const uchar4 *__restrict__ map,
    int *__restrict__ out, int K){
    extern __shared__ __align__(16) unsigned char s[];
    // z owns a disjoint input and output slice. Host validates every map entry < R.
    if(blockDim.x!=256 || blockDim.y!=1 || blockDim.z!=1 || gridDim.x!=N/TN ||
       gridDim.y!=M/TM || gridDim.z>170 || K<128 || K>65536 || K%128!=0) return;
    A+=blockIdx.z*(M/16)*R;
    B+=blockIdx.z*(N/16)*R;
    map+=blockIdx.z*K;
    out+=blockIdx.z*M*N;
    const int tid=threadIdx.x, w=tid>>5, lane=tid&31, wm=w/WCOLS, wn=w%WCOLS;
    const int y=blockIdx.y*TM, x=blockIdx.x*TN;
    auto ua=s;
    auto ub=s+TM*R;
    auto stage=reinterpret_cast<V*>(s+(TM+TN)*R);
    for(int t=tid;t<STRIPS*R;t+=256)
        reinterpret_cast<V*>(ua)[t]=A[y/16*R+t];
    // Rank-major B strips within a warp column, unique stride = 48 B for 128 x 384.
    for(int t=tid;t<TN/16*R;t+=256) {
        int col=t/R;
        reinterpret_cast<V*>(ub)[((col/BN)*R+(t%R))*BN+col%BN]=B[x/16*R+t];
    }
    __syncthreads();
    int acc[AM][BN][2][4]={};
    // PAGES=2 permits writes to the next page while peers read the current page.
    // One CTA barrier after each fill orders all reads of page i before reuse at i+2.
    constexpr int W=GROUP_K, P=PAGES, X=OWN_FIRST;
    static_assert(W>=1 && 4%W==0 && (P==1||P==2));
    static_assert(!X || (WROWS==1 && STRIPS==8));
    static_assert((TM+TN)*R+P*W*STRIPS*32*16<=101376);
    #pragma unroll 1
    for(int k=0;k<K;k+=W*32){
        auto page=stage+((k/(32*W))&(P-1))*(W*STRIPS*32);
        uchar4 c[W];
        V mine[W];
        #pragma unroll
        for(int g=0;g<W;g++){
            c[g]=map[k+g*32+lane];
            #pragma unroll
            for(int j=0;j<(STRIPS+7)/8;j++){
                const int si=w+j*8;
                if(si<STRIPS) {
                    V value=diff(ua+(si*R+c[g].x)*16,ua+(si*R+c[g].y)*16);
                    page[(g*STRIPS+si)*32+lane]=value;
                    if constexpr(X!=0) mine[g]=value;
                }
            }
        }
        __syncthreads();
        #pragma unroll
        for(int g=0;g<W;g++) {
            V br[BN];
            #pragma unroll
            for(int j=0;j<BN;j++)
                br[j]=diff(ub+((wn*R+c[g].z)*BN+j)*16,ub+((wn*R+c[g].w)*BN+j)*16);
            #pragma unroll
            for(int i=0;i<AM;i++) {
                int strip=X?(w^i):(wm*AM+i);
                V ar=(X && i==0)?mine[g]:page[(g*STRIPS+strip)*32+lane];
                #pragma unroll
                for(int j=0;j<BN;j++) {
                    mac(acc[i][j][0],ar,br[j].x,br[j].z);
                    mac(acc[i][j][1],ar,br[j].y,br[j].w);
                }
            }
        }
        if constexpr(P==1) __syncthreads();
    }
    #pragma unroll
    for(int i=0;i<AM;i++){
        #pragma unroll
        for(int j=0;j<BN;j++){
            #pragma unroll
            for(int h=0;h<2;h++){
                const int row=y+16*(X?(w^i):(wm*AM+i))+lane/4;
                const int col=x+16*(wn*BN+j)+h*8+2*(lane%4);
                #pragma unroll
                for(int l=0;l<4;l++)
                    out[(row+8*(l>>1))*N+col+(l&1)]=acc[i][j][h][l];
            }
        }
    }
}

