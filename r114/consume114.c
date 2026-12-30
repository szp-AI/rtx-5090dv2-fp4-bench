/* Fixed-size R107 final words and R112 intermediate reads. AVX-512F. Windows x64. */
#include <stddef.h>
#include <stdint.h>
#include <immintrin.h>
#if defined(_WIN32)
#define API __declspec(dllexport)
#else
#define API
#endif
enum { PAD=16384, OUTPUTS=4177920, STRIP=139264, ROWS=30, EMPTY=0x11111111 };
_Static_assert(STRIP*ROWS==OUTPUTS && STRIP%16==0 && PAD%64==0,"shape");
static inline __m512i pad_check(uint8_t *p,__m512i mask,__m512i diff,int clear) {
    for (size_t i=0;i<PAD;i+=64) {
        __m512i q=_mm512_loadu_si512(p+i);
        diff=_mm512_or_si512(diff,_mm512_xor_si512(q,mask));
        if (clear) _mm512_storeu_si512(p+i,_mm512_set1_epi32(EMPTY));
    }
    return diff;
}
API uint32_t consume114(uint8_t *page,size_t capacity,const uint32_t *final,size_t words,
                        uint32_t passes,uint32_t rotation,uint32_t token) {
    if (!page || !final || words!=OUTPUTS || rotation>=ROWS ||
        (passes!=0 && passes!=1 && passes!=3 && passes!=6) || (token!=0x96 && token!=0x69)) return 0;
    const size_t total=ROWS*(2*PAD+passes*STRIP*4);
    if (capacity!=total+2*PAD) return 0;
    uintptr_t a=(uintptr_t)page,b=(uintptr_t)final;
    if ((a|b)&15u || UINTPTR_MAX-a<capacity || UINTPTR_MAX-b<4*words ||
        (b<a+capacity && a<b+4*words)) return 0;
    __m512i diff=_mm512_setzero_si512();
    const __m512i empty=_mm512_set1_epi32(EMPTY);
    const __m512i word=_mm512_set1_epi32((int)(token*0x01010101u));
    diff=pad_check(page,_mm512_set1_epi32((int)0xa5a5a5a5u),diff,0);
    diff=pad_check(page+PAD+total,_mm512_set1_epi32(0x5a5a5a5a),diff,0);
    uint8_t *p=page+PAD;
    const uint32_t stride=passes ? ROWS/passes : 0;
    for (uint32_t j=0;j<ROWS;++j) {
        diff=pad_check(p,word,diff,1); p+=PAD;
        diff=pad_check(p,word,diff,1); p+=PAD;
        const uint32_t ticks=(j+1)*4096/31;
        const __m512 factor=_mm512_set1_ps((float)ticks/4096.0f);
        for (uint32_t step=0;step<passes;++step) {
            const size_t group=(j+7*rotation+step*stride)%ROWS;
            const uint32_t *v=final+group*STRIP;
            for (size_t x=0;x<STRIP;x+=16) {
                __m512 y=_mm512_castsi512_ps(_mm512_loadu_si512(v+x));
                __m512i expect=_mm512_castps_si512(_mm512_mul_ps(y,factor));
                __m512i actual=_mm512_loadu_si512(p+4*x);
                diff=_mm512_or_si512(diff,_mm512_xor_si512(actual,expect));
                _mm512_storeu_si512(p+4*x,empty);
            }
            p+=4*STRIP;
        }
    }
    return (uint32_t)(p==page+PAD+total && !_mm512_test_epi32_mask(diff,diff));
}
