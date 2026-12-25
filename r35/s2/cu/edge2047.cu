#define W33 0
#define K780_R32 0
#define K780_AP 0
#define K780_VEC 0
#define K780_BC 3
using uint32_t=unsigned; using uint8_t=unsigned char; using int32_t=int;
namespace std {
template <typename T, T... I> struct integer_sequence {};
template <typename T, int N> using make_integer_sequence = integer_sequence<T,0,1,2,3>;
}
namespace pearl {
template<int N> __device__ __forceinline__ unsigned rotl_xor(unsigned v, unsigned x) {
unsigned rot;
asm("shf.l.wrap.b32 %0, %1, %1, %2;" : "=r"(rot) : "r"(v), "n"(N));
return rot ^ x;
}
}
// R29: 0 original, 1 traversal control, 2 retain B, 3 retain B + early next tile.
#ifndef K780_BC
#define K780_BC 0
#endif
static_assert(K780_BC >= 0 && K780_BC <= 3);

// Placement knobs (MMA index 0..34 of a step at which an operation is issued) for the kernel
// tuning (README, "Kernel tuning"). The defaults are the measured best on an RTX PRO 4500.
// K780_MID 1: the steady-state loop carries no code for the final fold.
#ifndef K780_P0
#define K780_P0 5
#endif
#ifndef K780_P1
#define K780_P1 10
#endif
#ifndef K780_P2
#define K780_P2 12
#endif
#ifndef K780_P3
#define K780_P3 14
#endif
#ifndef K780_P4
#define K780_P4 25
#endif
#ifndef K780_P5
#define K780_P5 27
#endif
#ifndef K780_P6
#define K780_P6 29
#endif
#ifndef K780_P7
#define K780_P7 31
#endif
#ifndef K780_PL
#define K780_PL 20
#endif
#ifndef K780_MID
#define K780_MID 1
#endif
// Every variant of the library gets its own namespace and launch symbol.
#ifndef K780_NS
#define K780_NS k780
#endif
#ifndef K780_LAUNCH
#define K780_LAUNCH pm_k780_launch
#endif


#ifndef K780_AP
#define K780_AP 0
#endif
#ifndef K780_VEC
#define K780_VEC 0
#endif
static_assert(K780_AP==0 || K780_AP==1 || K780_AP==2 || K780_AP==4);
static_assert(K780_VEC==0 || K780_VEC==1);
static_assert(!K780_VEC || !K780_BC, "R29 requires bulk copies");
// K780_R32 1 packs, 2/3 compact/spread equivalent load phases, 4 spread only
#ifndef K780_R32
#define K780_R32 0
#endif
static_assert(K780_R32 >= 0 && K780_R32 <= 4);
static_assert(K780_R32 == 0 || (K780_BC == 3 && K780_VEC == 0 && K780_AP == 0));
namespace K780_NS {
constexpr int P0 = K780_P0, P1 = K780_P1, P2 = K780_P2, P3 = K780_P3, P4 = K780_P4, P5 = K780_P5, P6 = K780_P6, P7 = K780_P7, PL = K780_PL;
constexpr bool MIDX = K780_MID;
constexpr int BM = 160, BN = 256, WM = 80, WN = 64, MI = WM / 16, NJ = WN / 8, NT = 256;
constexpr int FA = BM / 16, FB = BN / 16, FR = FA + FB, RQ = (FR + 7) / 8;
constexpr int BASA = FA * 2048, BASB = FB * 2048, STG = FR * 512, TRACE = NT * 16 * 4;
constexpr int OFF_BA = 0, OFF_BB = BASA, OFF_STG = BASA + BASB, OFF_TR = OFF_STG + 2 * STG, OFF_BAR = OFF_TR + TRACE;
constexpr int SHARED = OFF_BAR + 16 + 512*K780_AP;
static_assert(SHARED <= 101376 - 1024);
static_assert(!K780_R32 || (PL == 20 && P2 >= 9 && P4 >= 19));
static_assert(P0 < P1 && P2 >= 2 * MI && P4 >= 4 * MI && RQ == 4);
// Order of the reads and writes of the two ldmatrix slots, and the MMA index range.
static_assert(P1 <= P4 && P4 <= P6 && P2 <= P3 && P3 <= P5 && P5 <= P7 && P0 >= 0 && P7 < (NJ - 1) * MI && PL >= 0 && PL < (NJ - 1) * MI);

// Pair offsets per K column: x = A (plus*16 | minus*16<<16), y = B.
using Pair = uint2;

struct Params {
  const uint8_t *basA, *basB;
  const Pair *pairs;
  const uint32_t *corr;
  int M, N, K;
  const uint32_t *key, *target;
  uint32_t *count, *ids;
  int cap;
  // Stop word (device memory, set by pm_mark before each chunk; null: never stop) and the tile
  // range [tile0, tile1) of this launch. A stopped launch returns at once; a started one runs to the end.
  const uint32_t *ctrl;
  int tile0, tile1;
};

#if K780_AP
__device__ __align__(16) Pair g_pairs[65536];
#else
__device__ Pair g_pairs[65536];
#endif
__device__ uint32_t g_zero[16];

__device__ __forceinline__ Pair ldpair(const Pair *p) {
  uint2 v;
  asm volatile("ld.global.nc.v2.u32 {%0,%1}, [%2];" : "=r"(v.x), "=r"(v.y) : "l"(p));
  return v;
}
__device__ __forceinline__ unsigned sa(const void *p) { return (unsigned)__cvta_generic_to_shared(p); }
__device__ __forceinline__ uint32_t ldvol(const uint32_t *p) {
  uint32_t v;
  asm volatile("ld.volatile.global.u32 %0, [%1];" : "=r"(v) : "l"(p) : "memory");
  return v;
}
#define LDSM(a, r) asm volatile("ldmatrix.sync.aligned.m16n16.x2.trans.shared.b8 {%0,%1,%2,%3}, [%4];" : "=r"(r[0]), "=r"(r[1]), "=r"(r[2]), "=r"(r[3]) : "r"(a) : "memory")
#define LDS4(a, r0, r1, r2, r3) asm volatile("ld.shared.v4.u32 {%0,%1,%2,%3}, [%4];" : "=r"(r0), "=r"(r1), "=r"(r2), "=r"(r3) : "r"(a) : "memory")
#define PLDSM(pv, a, r) asm volatile("{.reg .pred pp; setp.ne.u32 pp, %5, 0; @pp ldmatrix.sync.aligned.m16n16.x2.trans.shared.b8 {%0,%1,%2,%3}, [%4];}" : "+r"(r[0]), "+r"(r[1]), "+r"(r[2]), "+r"(r[3]) : "r"(a), "r"(pv) : "memory")
#define PSTS4(pv, a, r0, r1, r2, r3) asm volatile("{.reg .pred pp; setp.ne.u32 pp, %5, 0; @pp st.shared.v4.u32 [%0], {%1,%2,%3,%4};}" ::"r"(a), "r"(r0), "r"(r1), "r"(r2), "r"(r3), "r"(pv) : "memory")
#define PLDS4(pv, a, r0, r1, r2, r3) asm volatile("{.reg .pred pp; setp.ne.u32 pp, %5, 0; @pp ld.shared.v4.u32 {%0,%1,%2,%3}, [%4];}" : "+r"(r0), "+r"(r1), "+r"(r2), "+r"(r3) : "r"(a), "r"(pv) : "memory")
#define STS4(a, r0, r1, r2, r3) asm volatile("st.shared.v4.u32 [%0], {%1,%2,%3,%4};" ::"r"(a), "r"(r0), "r"(r1), "r"(r2), "r"(r3) : "memory")
__device__ __forceinline__ void mma(int32_t *c, const uint32_t *a, const uint32_t *b) {
  asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 {%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};"
               : "+r"(c[0]), "+r"(c[1]), "+r"(c[2]), "+r"(c[3])
               : "r"(a[0]), "r"(a[1]), "r"(a[2]), "r"(a[3]), "r"(b[0]), "r"(b[1]));
}

// The kernel body is a separate force-inlined function (this shapes the generated code).
// ptxas schedules this loop very sensitively: the tile-copy lambda, the pair-load lambda and the local copies of
// threadIdx.x and p.pairs below are part of the measured layout (-2.6 % cycles against 1b51df4), keep them.
__device__ __forceinline__ void body(const Params &p);
extern "C" __global__ __launch_bounds__(NT, 1) void edge2047(const __grid_constant__ Params p) { body(p); }
__device__ __forceinline__ void body(const Params &p) {
  extern __shared__ __align__(1024) uint8_t sm[];
  const uint32_t tidv = threadIdx.x;
#if W33
  // Map physical 0,1,6,7 to the exact same logical owners as 0,1,4,5.
  const int physical = tidv >> 5;
  const int warp = W33 ? (physical ^ ((physical & 4) >> 1)) : physical;
  const int lane = tidv & 31, wr = warp / (BN / WN), wc = warp % (BN / WN);
#else
  const int lane = tidv & 31, warp = tidv >> 5, wr = warp / (BN / WN), wc = warp % (BN / WN);
#endif
  const Pair *pbase = p.pairs;
  const int tilesN = p.N / BN, tiles = min(((p.M + BM - 1) / BM) * tilesN, p.tile1)  /* edge test only, storage rounded to 32800 rows */, S = p.K / 32;
  const unsigned bar = sa(sm + OFF_BAR), stg0 = sa(sm + OFF_STG);
  uint32_t *trace = (uint32_t *)(sm + OFF_TR);
  if (threadIdx.x == 0) {
    // Stop decision for the whole CTA, made once by thread 0 (shared word next to the mbarrier).
    const uint32_t stop = p.ctrl ? ldvol(p.ctrl) : 0u;
    asm volatile("st.shared.u32 [%0], %1;" ::"r"(bar + 8u), "r"(stop) : "memory");
    asm volatile("mbarrier.init.shared::cta.b64 [%0], 1;" ::"r"(bar) : "memory");
    asm volatile("fence.mbarrier_init.release.cluster;" ::: "memory");
  }
  __syncthreads();
  {
    uint32_t stop;
    asm volatile("ld.shared.u32 %0, [%1];" : "=r"(stop) : "r"(bar + 8u) : "memory");
    if (stop) return;
  }
  const int lastfrag = p.M / 16 - 1;
  const uint32_t cmask = (lane / 4 == 7) ? 0xffffffffu : 0u;
  // Rebuild roles: q0 own A fragment, q1/q2 own B fragment pairs, q3 extra A row (warps 0 and 5).
  const int fOwnA = wr * MI + wc, fExtra = wr * MI + 4;
  const unsigned xq = (warp == 0 || warp == 5) ? 1u : 0u, nxq = xq ^ 1u;
  unsigned rbase[RQ], roff[RQ];
#pragma unroll
  for (int q = 0; q < RQ; ++q) {
    const int f = q == 0 ? fOwnA : q == 1 ? FA + wc * (NJ / 2) + wr * 2 : q == 2 ? FA + wc * (NJ / 2) + wr * 2 + 1 : ((warp == 0 || warp == 5) ? fExtra : FR);
    rbase[q] = f < FA ? sa(sm + OFF_BA) + f * 2048 : sa(sm + OFF_BB) + (f < FR ? f - FA : 0) * 2048;
    roff[q] = f * 512 + lane * 16;
  }
  // Pairs of K step idx for this lane.
  auto ldp = [&](int idx) -> Pair {
    return ldpair(pbase + idx * 32 + lane);
  };
  unsigned aoff[MI], boff[NJ / 2];
#define RB(q) ((q) == 2 ? rbase[1] + 2048u : rbase[q])
#define RO(q) ((q) == 2 ? roff[1] + 512u : roff[q])
#define BO(jp) (((jp) & 1) ? boff[(jp) - 1] + 512u : boff[jp])
#pragma unroll
  for (int k = 0; k < MI; ++k) aoff[k] = (wr * MI + (k == 0 ? wc : ((k - 1) < wc ? k - 1 : k))) * 512 + lane * 16;
#pragma unroll
  for (int jp = 0; jp < NJ / 2; ++jp) boff[jp] = (FA + wc * (NJ / 2) + (jp < 2 ? wr * 2 + jp : (1 - wr) * 2 + jp - 2)) * 512 + lane * 16;
  unsigned phase = 0;
#if K780_BC >= 2
  auto issue = [&](int t, bool loadB) {
#else
  auto issue = [&](int t) {
#endif
    const int row_ = (t / tilesN) * BM, col_ = (t % tilesN) * BN;
    asm volatile("fence.proxy.async.shared::cta;" ::: "memory");
#if K780_BC >= 2
    asm volatile("mbarrier.arrive.expect_tx.shared::cta.b64 _, [%0], %1;" ::"r"(bar), "r"(BASA + (loadB ? BASB : 0)) : "memory");
#else
    asm volatile("mbarrier.arrive.expect_tx.shared::cta.b64 _, [%0], %1;" ::"r"(bar), "r"(BASA + BASB) : "memory");
#endif
    asm volatile("cp.async.bulk.shared::cta.global.mbarrier::complete_tx::bytes [%0], [%1], %2, [%3];" ::"r"(sa(sm + OFF_BA)), "l"(p.basA + size_t(row_ / 16) * 2048), "r"(BASA), "r"(bar) : "memory");
#if K780_BC >= 2
    if (loadB)
#endif
    asm volatile("cp.async.bulk.shared::cta.global.mbarrier::complete_tx::bytes [%0], [%1], %2, [%3];" ::"r"(sa(sm + OFF_BB)), "l"(p.basB + size_t(col_ / 16) * 2048), "r"(BASB), "r"(bar) : "memory");
  };
#if K780_BC
  // Balance columns INSIDE the current [tile0, tiles) only. Work per CTA
  // is identical to grid-stride traversal, including short final waves.
  const int jobs = tiles - p.tile0, grid = int(gridDim.x), rank = int(blockIdx.x);
  if (jobs <= rank || tilesN <= 0) return;
  const int allot = jobs / grid, extra = jobs % grid;
  const int take = allot + int(rank < extra);
  const int start = rank * allot + min(rank, extra);
  // First longCols local columns have a final partial-row element.
  const int height = jobs / tilesN, longCols = jobs % tilesN;
  const int split = longCols * (height + 1);
  const bool tall = start < split;
  const int major = tall ? start : start - split;
  const int width = height + int(tall); // nonzero even for jobs < tilesN
  int column = (tall ? 0 : longCols) + major / width;
  int tile = p.tile0 + column + (major % width) * tilesN;
  for (int iter = 0; iter < take; ++iter) {
    const bool advanceCol = tile >= tiles - tilesN;
    const int nextTile = (iter + 1 == take) ? tile :
        (advanceCol ? p.tile0 + column + 1 : tile + tilesN);
#else
  for (int tile = blockIdx.x + p.tile0; tile < tiles; tile += gridDim.x) {
#endif
    const int bm = tile / tilesN, bn = tile % tilesN, row = bm * BM;
    __syncthreads();
#if K780_VEC
    // 256 threads x (5 + 8) aligned 16 B copies. The baseline TMA path is preserved.
    #pragma unroll
    for(int z=0;z<13;++z){
      const unsigned off=16u*(tidv+256u*z);
      const uint8_t *from=z<5 ? p.basA+size_t(row/16)*2048+off :
                             p.basB+size_t((bn*BN)/16)*2048+(off-BASA);
      asm volatile("cp.async.cg.shared.global [%0], [%1], 16;"::"r"(sa(sm+off)),"l"(from):"memory");
    }
    asm volatile("cp.async.commit_group;":::"memory");
    asm volatile("cp.async.wait_group 0;":::"memory");
    __syncthreads();
#else
#if K780_BC == 3
    if (threadIdx.x == 0 && iter == 0) issue(tile, true);
#elif K780_BC == 2
    if (threadIdx.x == 0) issue(tile, iter == 0 || tile - p.tile0 < tilesN);
#else
    if (threadIdx.x == 0) issue(tile);
#endif
    asm volatile("{ .reg .pred q; L: mbarrier.try_wait.parity.shared::cta.b64 q, [%0], %1; @!q bra L; }" ::"r"(bar), "r"(phase) : "memory");
    phase ^= 1;
#endif
#if K780_AP
    // Two pages of AP K32 pair lists. S>=8 and S%4==0 in the supported host contract.
    // Use subtraction, not a power-of-two mask, for the producer wrap.
    const unsigned pair_shared=sa(sm+OFF_BAR+16);
    auto stage_pairs = [&](int next,int page) {
      const int from=next>=S ? next-S : next;
      if(tidv<16u*K780_AP){
        asm volatile("cp.async.cg.shared.global [%0], [%1], 16;" ::
            "r"(pair_shared+page*(256*K780_AP)+16u*tidv),
            "l"(pbase+from*32+2*tidv) : "memory");
      }
      asm volatile("cp.async.commit_group;":::"memory");
    };
    stage_pairs(4,0);
#endif
    const bool hasNonce = (row / 16 + FA - 1) >= lastfrag;
    int32_t acc[MI][NJ][4];
#pragma unroll
    for (int i = 0; i < MI; ++i)
#pragma unroll
      for (int j = 0; j < NJ; ++j)
#pragma unroll
        for (int c = 0; c < 4; ++c) acc[i][j][c] = 0;
    uint32_t rr[2][2][4]={};
    uint32_t ov[4];
    auto ldsm2 = [&](Pair pr, int q, int slot) {
      const unsigned pw = (q == 1 || q == 2) ? pr.y : pr.x;
      const unsigned po = __byte_perm(pw, 0, 0x4410), mo = pw >> 16;
      if (q == 3) {
        PLDSM(xq, RB(q) + po, rr[slot][0]);
        PLDSM(xq, RB(q) + mo, rr[slot][1]);
      } else {
        LDSM(RB(q) + po, rr[slot][0]);
        LDSM(RB(q) + mo, rr[slot][1]);
      }
    };
    auto sts2 = [&](unsigned stg, int q, int slot, int s, bool corr) {
      uint32_t a0 = rr[slot][0][0] + 0x40404040u - rr[slot][1][0], a1 = rr[slot][0][1] + 0x40404040u - rr[slot][1][1],
               a2 = rr[slot][0][2] + 0x40404040u - rr[slot][1][2], a3 = rr[slot][0][3] + 0x40404040u - rr[slot][1][3];
      const bool isA = (q == 0 || q == 3);
      const int fq = q == 0 ? fOwnA : fExtra;
      if (corr && hasNonce && isA && row / 16 + fq == lastfrag) {
        a1 -= cmask & p.corr[(s * 4 + lane % 4) * 2];
        a3 -= cmask & p.corr[(s * 4 + lane % 4) * 2 + 1];
      }
      ov[0] = a0; ov[1] = a1; ov[2] = a2; ov[3] = a3;
      if (q == 3) PSTS4(xq, stg + RO(q), a0, a1, a2, a3);
      else if (!isA) STS4(stg + RO(q), a0, a2, a1, a3);
      else STS4(stg + RO(q), a0, a1, a2, a3);
    };
    uint32_t af[2][MI][4], bf[NJ - 1][2], b7[2][2];
    // Prologue: stage 0 stored; q0, q1 of stage 1 loaded.
    {
      Pair pr = __ldg(pbase + lane);
#pragma unroll
      for (int q = 0; q < RQ; q += 2) {
        ldsm2(pr, q, 0);
        ldsm2(pr, q + 1, 1);
        sts2(stg0, q, 0, 0, true);
        sts2(stg0, q + 1, 1, 0, true);
      }
    }
    Pair prC = __ldg(pbase + 32 + lane);
    ldsm2(prC, 0, 0);
    ldsm2(prC, 1, 1);
    Pair prN = __ldg(pbase + 64 + lane), prNN = __ldg(pbase + ((S > 3 ? 96 : 0) + lane)), prL = prNN;
#if K780_AP
    asm volatile("cp.async.wait_group 0;":::"memory");
#endif
    asm volatile("bar.sync 0;" ::: "memory");
#pragma unroll
    for (int k = 0; k < MI; ++k) LDS4(stg0 + aoff[k], af[0][k][0], af[0][k][1], af[0][k][2], af[0][k][3]);
#pragma unroll
    for (int jp = 0; jp < NJ / 2 - 1; ++jp) LDS4(stg0 + BO(jp), bf[2 * jp][0], bf[2 * jp][1], bf[2 * jp + 1][0], bf[2 * jp + 1][1]);
    LDS4(stg0 + BO(NJ / 2 - 1), bf[NJ - 2][0], bf[NJ - 2][1], b7[0][0], b7[0][1]);
    uint32_t hacc = 0;
    // FOLD: last step of a 4-step group; FZ: streamed fold of the previous group.
    auto step = [&]<int PAR, int FOLD = 2, int FZ = 0>(const int s, const unsigned nxt, const bool doStore, const bool doIssue, const bool doLoad, const bool corr) {
      constexpr int Q = PAR, O = PAR ^ 1;
#if K780_R32
#pragma unroll
      for (int pp = 0; pp < (NJ - 1) * MI; ++pp) {
        // First 8 lanes of each 10 issue slots visit 4 rows x 2 columns.
        // All 5 rows of each column pair finish before the corresponding bf rewrite.
        const int m = pp % 10;
        const int i = pp < 30 ? m / 2 : pp - 30;
        const int j = pp < 30 ? (pp / 10) * 2 + (m & 1) : 6;
        if (FZ) hacc ^= uint32_t(acc[i][j][0]) ^ uint32_t(acc[i][j][1]) ^ uint32_t(acc[i][j][2]) ^ uint32_t(acc[i][j][3]);
        mma(acc[i][j], af[Q][i], bf[j]);
        if (doStore) {
          if (pp == P0) { sts2(nxt, 0, 0, s + 1, corr); af[O][0][0] = ov[0]; af[O][0][1] = ov[1]; af[O][0][2] = ov[2]; af[O][0][3] = ov[3]; }
          if (pp == P1) ldsm2(prC, 2, 0);
          if (pp == P2) { sts2(nxt, 1, 1, s + 1, corr); bf[0][0] = ov[0]; bf[0][1] = ov[2]; bf[1][0] = ov[1]; bf[1][1] = ov[3]; }
          if (pp == P3) ldsm2(prC, 3, 1);
          if (pp == P4) { sts2(nxt, 2, 0, s + 1, corr); bf[2][0] = ov[0]; bf[2][1] = ov[2]; bf[3][0] = ov[1]; bf[3][1] = ov[3]; }
          if (pp == P5) { sts2(nxt, 3, 1, s + 1, corr); af[O][MI - 1][0] = ov[0]; af[O][MI - 1][1] = ov[1]; af[O][MI - 1][2] = ov[2]; af[O][MI - 1][3] = ov[3]; }
        }
#if K780_AP
        if (pp == P0 && !(s & (K780_AP-1)))
          stage_pairs(s+4+K780_AP,((s/K780_AP)&1)^1);
        if (pp == PL) {
          const unsigned addr=pair_shared+256u*(s&(2*K780_AP-1))+8u*lane;
          asm volatile("ld.shared.v2.u32 {%0,%1}, [%2];" : "=r"(prL.x),"=r"(prL.y) : "r"(addr) : "memory");
        }
#else

#if K780_R32 == 2 || K780_R32 == 3
        if (pp == PL - 4 + (5) && !(warp & 2)) prL = ldp((s + 4) & (S - 1));
        if (pp == PL + 4 + (5) && (warp & 2)) prL = ldp((s + 4) & (S - 1));
#else
        if (pp == PL) prL = ldp((s + 4) & (S - 1));
#endif

#endif
        if (doIssue) {
          if (pp == P6) ldsm2(prN, 0, 0);
          if (pp == P7) ldsm2(prN, 1, 1);
        }
      }
#else
#pragma unroll
      for (int pp = 0; pp < (NJ - 1) * MI; ++pp) {
        const int j = pp / MI, i = pp % MI;
        if (FZ) hacc ^= uint32_t(acc[i][j][0]) ^ uint32_t(acc[i][j][1]) ^ uint32_t(acc[i][j][2]) ^ uint32_t(acc[i][j][3]);
        mma(acc[i][j], af[Q][i], bf[j]);
        if (doStore) {
          if (pp == P0) { sts2(nxt, 0, 0, s + 1, corr); af[O][0][0] = ov[0]; af[O][0][1] = ov[1]; af[O][0][2] = ov[2]; af[O][0][3] = ov[3]; }
          if (pp == P1) ldsm2(prC, 2, 0);
          if (pp == P2) { sts2(nxt, 1, 1, s + 1, corr); bf[0][0] = ov[0]; bf[0][1] = ov[2]; bf[1][0] = ov[1]; bf[1][1] = ov[3]; }
          if (pp == P3) ldsm2(prC, 3, 1);
          if (pp == P4) { sts2(nxt, 2, 0, s + 1, corr); bf[2][0] = ov[0]; bf[2][1] = ov[2]; bf[3][0] = ov[1]; bf[3][1] = ov[3]; }
          if (pp == P5) { sts2(nxt, 3, 1, s + 1, corr); af[O][MI - 1][0] = ov[0]; af[O][MI - 1][1] = ov[1]; af[O][MI - 1][2] = ov[2]; af[O][MI - 1][3] = ov[3]; }
        }
#if K780_AP
        if (pp == P0 && !(s & (K780_AP-1)))
          stage_pairs(s+4+K780_AP,((s/K780_AP)&1)^1);
        if (pp == PL) {
          const unsigned addr=pair_shared+256u*(s&(2*K780_AP-1))+8u*lane;
          asm volatile("ld.shared.v2.u32 {%0,%1}, [%2];" : "=r"(prL.x),"=r"(prL.y) : "r"(addr) : "memory");
        }
#else
        if (pp == PL) prL = ldp((s + 4) & (S - 1));
#endif
        if (doIssue) {
          if (pp == P6) ldsm2(prN, 0, 0);
          if (pp == P7) ldsm2(prN, 1, 1);
        }
      }
#endif
      prC = prN;
      prN = prNN;
      prNN = prL;
#if K780_AP
      if((s&(K780_AP-1))==K780_AP-1)
        asm volatile("cp.async.wait_group 0;":::"memory");
#endif
      asm volatile("bar.sync 0;" ::: "memory");
#if K780_BC == 3
      // At S-2 all final basis reads are complete across the CTA after bar.sync.
      // S-1 consumes only registers and stage storage. Never issue past the chunk.
      if constexpr (PAR == 0) {
        if (doStore && !doIssue && iter + 1 < take && tidv == 0)
          issue(nextTile, true);
      }
#endif
      // Deferred column 7 with the current A set; loads of the next stage.
#pragma unroll
      for (int i = 0; i < MI; ++i) {
        if (FZ) hacc ^= uint32_t(acc[i][NJ - 1][0]) ^ uint32_t(acc[i][NJ - 1][1]) ^ uint32_t(acc[i][NJ - 1][2]) ^ uint32_t(acc[i][NJ - 1][3]);
        mma(acc[i][NJ - 1], af[Q][i], b7[Q]);
        if (doLoad) {
          const int k = i + 1;
          if (k < MI) {
            if (k == MI - 1) PLDS4(nxq, nxt + aoff[k], af[O][k][0], af[O][k][1], af[O][k][2], af[O][k][3]);
            else LDS4(nxt + aoff[k], af[O][k][0], af[O][k][1], af[O][k][2], af[O][k][3]);
          } else {
            LDS4(nxt + BO(2), bf[4][0], bf[4][1], bf[5][0], bf[5][1]);
            LDS4(nxt + BO(3), bf[6][0], bf[6][1], b7[O][0], b7[O][1]);
          }
        }
      }
      if (FZ) {
        const int stp = (s >> 2) - 1, slot = stp & 15;
        trace[slot * NT + threadIdx.x] = stp < 16 ? hacc : pearl::rotl_xor<13>(trace[slot * NT + threadIdx.x], hacc);
        hacc = 0;
      }
      if (FOLD == 2 ? ((s & 3) == 3) : (FOLD == 1 && s == S - 1)) {
        uint32_t hx[NJ];
#pragma unroll
        for (int j = 0; j < NJ; ++j) {
          uint32_t v[MI * 4];
#pragma unroll
          for (int i = 0; i < MI; ++i) { v[i * 4] = acc[i][j][0]; v[i * 4 + 1] = acc[i][j][1]; v[i * 4 + 2] = acc[i][j][2]; v[i * 4 + 3] = acc[i][j][3]; }
          // Export just before the last fold while the accumulator words are live.
          if (s == S - 1) {
            #pragma unroll
            for (int i=0;i<MI*4;i++) p.ids[205*4096+(j*MI*4+i)*NT+threadIdx.x]=v[i];
          }
          uint32_t t;
          asm volatile("lop3.b32 %0, %1, %2, %3, 0x96;" : "=r"(t) : "r"(v[0]), "r"(v[1]), "r"(v[2]));
#pragma unroll
          for (int k = 3; k + 1 < MI * 4; k += 2) asm volatile("lop3.b32 %0, %1, %2, %3, 0x96;" : "=r"(t) : "r"(t), "r"(v[k]), "r"(v[k + 1]));
          if ((MI * 4 - 3) % 2) asm volatile("xor.b32 %0, %1, %2;" : "=r"(t) : "r"(t), "r"(v[MI * 4 - 1]));
          hx[j] = t;
        }
        uint32_t h01, h23, h45, h67, h;
        asm volatile("xor.b32 %0, %1, %2;" : "=r"(h01) : "r"(hx[0]), "r"(hx[1]));
        asm volatile("xor.b32 %0, %1, %2;" : "=r"(h23) : "r"(hx[2]), "r"(hx[3]));
        asm volatile("xor.b32 %0, %1, %2;" : "=r"(h45) : "r"(hx[4]), "r"(hx[5]));
        asm volatile("xor.b32 %0, %1, %2;" : "=r"(h67) : "r"(hx[6]), "r"(hx[7]));
        asm volatile("lop3.b32 %0, %1, %2, %3, 0x96;" : "=r"(h) : "r"(h01), "r"(h23), "r"(h45));
        asm volatile("xor.b32 %0, %1, %2;" : "=r"(h) : "r"(h), "r"(h67));
        const int stp = s >> 2, slot = stp & 15;
        trace[slot * NT + threadIdx.x] = stp < 16 ? h : pearl::rotl_xor<13>(trace[slot * NT + threadIdx.x], h);
      }
    };
    const unsigned b0 = stg0, b1 = stg0 + STG;
    // Four steps per loop iteration. mode 0: first group, 1: steady state, 2: last group.
    // MID: steady-state group; its last step is never the last step of the tile, so it carries no final-fold code.
    auto grp = [&]<bool FIRST, bool MID, int... k>(std::integer_sequence<int, k...>, const int s0, const int mode) {
      (step.template operator()<(k & 1), ((k & 3) == 3 && !(MID && MIDX)) ? 1 : 0, ((k & 3) == 0 && !(FIRST && k == 0)) ? 1 : 0>(
           s0 + k, (k & 1) ? b0 : b1, mode != 2 || s0 + k < S - 1, mode != 2 || s0 + k < S - 2, mode != 2 || s0 + k < S - 1, mode == 0 && k == 0),
       ...);
    };
    grp.template operator()<true, false>(std::make_integer_sequence<int, 4>{}, 0, 0);
#pragma unroll 1
    for (int s = 4; s < S - 4; s += 4) grp.template operator()<false, true>(std::make_integer_sequence<int, 4>{}, s, 1);
    grp.template operator()<false, false>(std::make_integer_sequence<int, 4>{}, S - 4, 2);
    #pragma unroll
    for (int j=0; j<16; j++) p.ids[(tile*16+j)*NT + warp*32 + lane] = trace[j*NT + threadIdx.x];
#if K780_BC
    column += int(advanceCol);
    tile = nextTile;
#endif
  }
}

}
