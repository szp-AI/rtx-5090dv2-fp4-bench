// Read-only access to the measured output. One unique ticket per CTA.
// test127.cpp uses the same body with a serial CTA model on the CPU.
using u32 = unsigned;
using u64 = unsigned long long;
using i16 = short;
static_assert(sizeof(u32)==4 && sizeof(u64)==8 && sizeof(float)==4 && sizeof(i16)==2);
#define CHECK_FN static __device__ __forceinline__
CHECK_FN float number(u32 x) { return __uint_as_float(x); }
CHECK_FN u32 bits(float x) { return __float_as_uint(x); }
CHECK_FN int scale_at(unsigned j) { return int(4096u*(j+1u)/31u); }
CHECK_FN i16 extract_unit(u32 x) {
    const u32 a=x & 0x7fffffffu;
    if (a>bits(270336.0f)) return 32767; // NaN, infinity or outside +/-2048*132.
    const int t=int(number(a)/132.0f+0.5f);
    return i16((x>>31)?-t:t);
}
CHECK_FN bool valid(u32 x, i16 unit, int p) {
    const int v=int(unit);
    return (unsigned(v+2048)<=4096u) & (x==bits(float(v*p)));
}
CHECK_FN u64 ticket(unsigned job,unsigned j,unsigned block) {
    const u32 lo=0x80808080u | (job&127u) | ((job&16256u)<<1) |
                 ((job&2080768u)<<2) | (j<<24);
    const u32 hi=0xdfe18080u | (block&127u) | ((block&16256u)<<1);
    return (u64(hi)<<32) | lo;
}
// base and cache are allocation starts. Each has 16 KiB of guard on each side.
// Tickets point to the payload of a third padded buffer cleared before job 0..2097151.
extern "C" __global__ __launch_bounds__(256)
void verify127(const u32* __restrict__ base, u32* __restrict__ cache,
               u64* __restrict__ tickets, unsigned job, unsigned j, unsigned guard) {
    if (gridDim.x!=1020u || gridDim.y!=1u || gridDim.z!=1u || blockDim.x!=256u ||
        blockDim.y!=1u || blockDim.z!=1u || j>30u || job>=2097152u ||
        (guard!=0x96969696u && guard!=0x69696969u)) return;
    constexpr unsigned pad=4096, words=4177920;
    const unsigned g=blockIdx.x*256u+threadIdx.x;
    unsigned errors=0;
    if (g<pad) {
        errors |= base[g]^guard;
        errors |= base[pad+words+g]^guard;
        errors |= cache[g]^(~guard);
        errors |= cache[pad+words/2+g]^(~guard);
    }
    const int p=scale_at(j);
    // Each CTA owns a contiguous 4096-word half-panel. Each thread visits 8 pairs.
    #pragma unroll
    for (unsigned t=0;t<8u;++t) {
        const unsigned k=2048u*blockIdx.x+256u*t+threadIdx.x;
        const u32 a=base[pad+2u*k], b=base[pad+2u*k+1u];
        i16 x,y;
        if (j==0u) {
            x=extract_unit(a); y=extract_unit(b);
            cache[pad+k]=(u32(x)&65535u)|(u32(y)<<16);
        } else {
            const u32 pair=cache[pad+k];
            x=i16(pair&65535u); y=i16(pair>>16);
        }
        errors |= unsigned(!valid(a,x,p)) | unsigned(!valid(b,y,p));
    }
    const int count=__syncthreads_count(errors!=0u);
    if (!threadIdx.x) {
        const u64 ok=ticket(job,j,blockIdx.x);
        tickets[1020u*j+blockIdx.x]=count ? ~ok : ok;
    }
}
