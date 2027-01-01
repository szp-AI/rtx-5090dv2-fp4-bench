// clang++ -x c++ -std=c++20 -O3 -fno-fast-math test127.cpp -o test127
#include <stdio.h>
#include <stdlib.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
// Simulate a CUDA block in descending lane order. There is one collect-and-vote,
// after the loads and before thread 0 writes, with no lane-to-lane data flow.
#define __global__
#define __launch_bounds__(a)
#define __device__
#define __forceinline__ inline
struct dim { unsigned x,y,z; };
static dim gridDim{1020,1,1},blockDim{256,1,1},blockIdx{},threadIdx{};
static inline unsigned __float_as_uint(float f) { return __builtin_bit_cast(unsigned,f); }
static inline float __uint_as_float(unsigned x) { return __builtin_bit_cast(float,x); }
static unsigned votes,visits;
static int __syncthreads_count(bool b) {
    if (threadIdx.x==255) votes=visits=0;
    ++visits;
    votes+=unsigned(b);
    return int(votes);
}
#include "verify127.cu"
static void demand(bool v,int line) {
    if (!v) { fprintf(stderr,"failed at line %d\n",line); exit(1); }
}
#define OK(x) demand((x),__LINE__)
static u64 spec(unsigned id,unsigned j,unsigned b) {
    return 0xdfe1808080808080ull +
      u64(id%128) + (u64(id/128%128)<<8) + (u64(id/16384)<<16) +
      (u64(j)<<24) + (u64(b%128)<<32) + (u64(b/128)<<40);
}
static void faults() {
    u64 flips=0,anchors=0,opposite=0,bad_unit=0;
    for (int u=-2048;u<=2048;u++) {
        const u32 f=bits(float(132*u));
        OK(extract_unit(f)==u);
        for (int j=0;j<31;j++) {
            const int p=(4096*(j+1))/31;
            const u32 v=bits(float(u*p));
            OK(scale_at(unsigned(j))==p && valid(v,i16(u),p));
            for (unsigned k=0;k<32;k++) {
                const u32 changed=v^(1u<<k);
                OK(!valid(changed,i16(u),p)); ++flips;
                if (j==0) {
                    const i16 a=extract_unit(changed);
                    // A locally consistent anchor error must fail the next exact prefix.
                    if (valid(changed,a,p)) { ++anchors; OK(!valid(bits(float(u*264)),a,264)); }
                }
            }
            for (unsigned k=0;k<16;k++) {
                OK(!valid(v,i16(unsigned(u)^(1u<<k)),p)); ++bad_unit;
            }
            if (u) { OK(!valid(v,i16(-u),p)); ++opposite; }
        }
    }
    const u32 bad[]={0x80000000u,1,0xff800000u,0x7f800000u,0x7f810001u,0xffc1a105u,
                     0x7f7fffffu,0x80000001u,0x96969696u,0x69696969u,0x70707070u};
    for (u32 v:bad) OK(!valid(v,extract_unit(v),132));
    // A wrong but self-consistent full sequence is rejected at the CPU endpoint.
    for (unsigned j=0;j<31;j++) {
        const int p=scale_at(j);
        OK(valid(bits(float(37*p)),37,p));
        OK(bits(float(37*p))!=bits(float(38*p)));
    }
    // The two 32-bit halves are disjoint. Check all job values, stages and CTAs.
    volatile u64 digest=0;
    for (unsigned id=0;id<2097152;id++) {
        const unsigned j=id%31,b=id%1020;
        const u64 key=ticket(id,j,b);
        OK(key==spec(id,j,b) && ((key&0x8080808080808080ull)==0x8080808080808080ull));
        digest=digest^key;
    }
    for (unsigned j=0;j<31;j++) for (unsigned b=0;b<1020;b++) {
        OK(ticket(0,j,b)==spec(0,j,b));
        OK(ticket(2097151,j,b)==spec(2097151,j,b));
    }
    printf("%llu %llu %llu %llu %llu\n",flips,bad_unit,anchors,opposite,u64(digest));
}
static constexpr unsigned N=4177920,PAD=4096,COUNT=1020*31;
static u32 body[N],base[N+2*PAD],cache[N/2+2*PAD];
static u64 keys[COUNT+PAD];
static void invoke(unsigned job,unsigned j,unsigned b,unsigned guard) {
    blockIdx.x=b;
    for (unsigned t=256;t;) {
        threadIdx.x=--t;
        verify127(base,cache,keys+PAD/2,job,j,guard);
    }
}
static void prepare(unsigned m) {
    for (unsigned i=0;i<N+2*PAD;i++) base[i]=m;
    for (unsigned i=0;i<N/2+2*PAD;i++) cache[i]=~m;
    for (unsigned i=0;i<COUNT+PAD;i++)
        keys[i]=(i<PAD/2||i>=COUNT+PAD/2)?(u64(m)<<32)+m:0;
}
static void inject() {
    constexpr u32 m=0x96969696u;
    prepare(m);
    for(unsigned i=0;i<N;i++) base[PAD+i]=bits(132.0f);
    for (unsigned b=0;b<1020;b++) {
        invoke(0,0,b,m);
        OK(keys[PAD/2+b]==spec(0,0,b));
    }
    for(unsigned i=0;i<N;i++) base[PAD+i]=bits(264.0f);
    unsigned checks=0;
    for (unsigned b=0;b<1020;b++) {
        const unsigned k=PAD/2+1020+b;
        const u64 key=spec(0,1,b);
        auto fail=[&](u32 &x,u32 flip) {
            x^=flip; keys[k]=0; invoke(0,1,b,m); OK(keys[k]==~key);
            x^=flip; keys[k]=0; invoke(0,1,b,m); OK(keys[k]==key); ++checks;
        };
        // Put a transient at every CTA, including the lane preceding its vote.
        fail(base[PAD+4096*b],0x80000000u);
        fail(base[PAD+4096*b+4095],1u);
        fail(cache[PAD+2048*b+1023],0x00010000u);
        if (b<16) {
            for (unsigned q=0;q<256;q++) {
                const unsigned p=b*256+q;
                fail(base[p],1u<<(q%32)); fail(base[PAD+N+p],1u<<(q%32));
                fail(cache[p],1u<<(q%32)); fail(cache[PAD+N/2+p],1u<<(q%32));
            }
        }
    }
    // Missing/invalid producer invocation leaves a bytewise impossible success.
    auto omit=[&](unsigned id,unsigned j,unsigned guard) {
        for (unsigned i=0;i<COUNT;i++) keys[PAD/2+i]=0;
        invoke(id,j,0,guard);
        for (unsigned i=0;i<COUNT;i++) OK(keys[PAD/2+i]==0);
    };
    omit(2097152,0,m); omit(0,31,m); omit(0,0,0);
    blockDim.x=128; omit(0,1,m); blockDim.x=256;
    gridDim.x=1021; omit(0,1,m); gridDim.x=1020;
    gridDim.z=2; omit(0,1,m); gridDim.z=1;
    OK(checks==19444);
    printf("%u 6\n",checks);
}
static void feed() {
#ifdef _WIN32
    OK(_setmode(_fileno(stdin),_O_BINARY)!=-1);
#endif
    unsigned n=0;
    for (;;){
        size_t got=fread(body,1,sizeof(body),stdin);
        if (!got) break;
        OK(got==sizeof(body) && n<8);
        const u32 m=n%2?0x96969696u:0x69696969u;
        prepare(m);
        for(unsigned j=0;j<31;j++){
            const float factor=float((4096*(j+1))/31)/4096.0f;
            for (unsigned i=0;i<N;i++) base[PAD+i]=bits(number(body[i])*factor);
            for (unsigned b=0;b<1020;b++) {
                invoke(n,j,b,m);
                OK(visits==256 && votes==0);
            }
            for (unsigned i=0;i<N;i++) OK(base[PAD+i]==bits(number(body[i])*factor));
        }
        for (unsigned i=0;i<COUNT+PAD;i++)
            OK(keys[i]==((i<PAD/2||i>=COUNT+PAD/2)?(u64(m)<<32)+m:spec(n,(i-PAD/2)/1020,(i-PAD/2)%1020)));
        ++n;
    }
    OK(feof(stdin)&&!ferror(stdin)&&n==8);
    printf("%u %llu %llu\n",n,u64(n)*31*N,u64(n)*COUNT);
}
int main(int argc,char **argv) {
    if (argc==1) { faults(); inject(); }
    else { OK(argc==2 && argv[1][0]=='8' && argv[1][1]==0); feed(); }
}
