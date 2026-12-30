/* Reconstruct full K from its three physical planes, then multiply it.
 * CPU-only C17. Same signed inputs for the scalar and vector paths.
 * No generator, spectrum, pseudorandom parameters or reference used. */
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#if defined(__AVX512VNNI__)
#include <immintrin.h>
#endif
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API
#endif
typedef uint8_t u8;
typedef int8_t i8;
typedef uint32_t u32;
typedef uint64_t u64;
enum { PLANE=8192, STRIDE=3*PLANE, HEIGHT=128, WIDTH=64, DEPTH=128 };
/* Each 16-row A block or 8-row B block is 32 lanes of 4 registers.
 * The outer four-lane groups cover low rows. The high row in A
 * uses the odd registers. K64 stores each nibble in bits 2..5. */
static unsigned code(const u8 *tile,unsigned side,unsigned plane,unsigned row,unsigned k){
    unsigned n=plane?4:8;
    unsigned frag=side?8+row/8:row/16;
    unsigned lane=(row%8)*4+k/n%4;
    unsigned reg=side?k/(4*n):2*(k/(4*n))+((row/8)&1);
    const u8 *raw=tile+plane*PLANE+frag*512+lane*16+reg*4;
    if(plane){
        unsigned v=raw[k%4];
        return (v&195)?16:v>>2;
    }
    return (raw[(k/2)%4]>>(4*(k%2)))&15;
}
static int parse(const u8 *wire,const u32 *meta,u8 a[HEIGHT][DEPTH],i8 b[WIDTH][DEPTH],u64 *bins){
    if(meta[8]!=0x7f7f7f7f)return 1;
    unsigned used[8];
    for(unsigned j=0;j<8;j++){
        unsigned q=meta[j]&15,lo=q%4,hi=q/4;
        if(lo>=hi||meta[j]!=q*0x11111111u)return 2;
        used[j]=(1u<<lo)|(1u<<hi);
        bins[q]+=16*16;
    }
    if(used[0]+used[4]!=15||(used[0]&used[4]))return 3;
    for(unsigned j=1;j<8;j++)if(used[j]!=used[j&4])return 4;
    /* In half units, present A is -1 or +1. Store the value plus one,
     * so an absent A uses 1 and the scalar path can subtract the bias. */
    memset(a,1,HEIGHT*DEPTH);
    for(unsigned r=0;r<HEIGHT;r++){
        unsigned q=meta[r/16]&15;
        for(unsigned j=0;j<64;j++){
            unsigned x=code(wire,0,0,r,j);
            unsigned u=j%4,t=(u%2)*2+u/2;
            unsigned local=(j/4)*4+t;
            unsigned z=code(wire,0,1+local/32,r,local%32);
            if((x&7)!=1)return 5;
            if(z!=x)return 6;
            unsigned pair=(q>>(2*(u/2)))&3;
            unsigned col=(j/4)*8+pair*2+(u%2);
            unsigned perm=(local/2)*4+((q>>(2*(local%2)))&3);
            if(perm/8!=col/8||(perm%8)!=(col%2)*4+(col%8)/2)return 7;
            a[r][col]=(x&8)?0:2;
        }
    }
    for(unsigned v=0;v<WIDTH;v++)for(unsigned k=0;k<DEPTH;k++){
        unsigned x=code(wire,1,0,v,k);
        unsigned mag=x&7;
        if(mag==0||mag>2)return 8;
        unsigned perm=k/8*8+(k%2)*4+(k%8)/2;
        if(x!=code(wire,1,1+perm/64,v,perm%64))return 9;
        b[v][k]=(i8)((x&8)?-(int)mag:(int)mag);
    }
    return 0;
}
static void scalar(const u8 a[HEIGHT][DEPTH],const i8 b[WIDTH][DEPTH],float *out){
    for(unsigned r=0;r<HEIGHT;r++)for(unsigned v=0;v<WIDTH;v++){
        int dot=0;
        for(unsigned k=0;k<DEPTH;k++)dot+=((int)a[r][k]-1)*(int)b[v][k];
        out[r*WIDTH+v]=(float)dot*16384.0f;
    }
}
#if defined(__AVX512VNNI__)
static void vnni(const u8 a[HEIGHT][DEPTH],const i8 b[WIDTH][DEPTH],float *out){
    /* B in strips of 16 columns by 4 signed K coordinates. With the
     * A bias added, subtract one copy of each corresponding column sum. */
    for(unsigned v=0;v<WIDTH;v+=16){
        _Alignas(64) u32 strip[32][16];
        for(unsigned j=0;j<16;j++)for(unsigned k=0;k<32;k++)
            memcpy(&strip[k][j],&b[v+j][4*k],4);
        __m512i sum=_mm512_setzero_epi32(),ones=_mm512_set1_epi8(1);
        for(unsigned k=0;k<32;k++)
            sum=_mm512_dpbusd_epi32(sum,ones,_mm512_load_si512(strip[k]));
        __m512i bias=_mm512_sub_epi32(_mm512_setzero_epi32(),sum);
        for(unsigned r=0;r<HEIGHT;r+=8){
            __m512i acc[8];
            for(unsigned i=0;i<8;i++)acc[i]=bias;
            for(unsigned k=0;k<32;k++){
                __m512i right=_mm512_load_si512(strip[k]);
                for(unsigned i=0;i<8;i++){
                    int t;
                    memcpy(&t,&a[r+i][4*k],4);
                    acc[i]=_mm512_dpbusd_epi32(acc[i],_mm512_set1_epi32(t),right);
                }
            }
            for(unsigned i=0;i<8;i++){
                __m512 x=_mm512_cvtepi32_ps(acc[i]);
                _mm512_storeu_ps(out+(r+i)*WIDTH+v,_mm512_mul_ps(x,_mm512_set1_ps(16384.f)));
            }
        }
    }
}
#endif
API int decode88(const u8 *wire,const u32 *meta,unsigned tiles,unsigned mode,float *out,u64 *bins){
    if(!tiles||tiles>510||mode>1||!wire||!meta||!out||!bins)return -1;
    for(unsigned j=0;j<16;j++)bins[j]=0;
    for(unsigned t=0;t<tiles;t++){
        _Alignas(64) u8 a[HEIGHT][DEPTH];
        _Alignas(64) i8 b[WIDTH][DEPTH];
        int e=parse(wire+STRIDE*t,meta+9*t,a,b,bins);
        if(e)return e;
        if(mode){
#if defined(__AVX512VNNI__)
            vnni(a,b,out);
#else
            return -2;
#endif
        }else scalar(a,b,out);
        out+=HEIGHT*WIDTH;
    }
    return 0;
}
