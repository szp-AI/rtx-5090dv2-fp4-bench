// SPDX-License-Identifier: ISC
// Experimental split warp tile for the K780 packed basis. Insert via k780_device.py.
// Reuses the pinned source's Params, LDSM/LDS4/STS4/ldpair and mma helpers.
// A logical 160x256 tile still contains eight groups of 32 lanes.
constexpr int NG = TM/80 * (TN/64), NW=NG*PART, NT2=NW*32;
constexpr int SUB=(160/TM)*(256/TN), AF=TM/16, BF=TN/16, F=AF+BF;
constexpr int PAIR_COLS=4/PART, JN=2*PAIR_COLS, REBUILD=(F+NW-1)/NW;
constexpr int BASE=2048*F, STAGE=512*F, HIST=BASE+STAGES*STAGE;
constexpr int BYTES=HIST+(REGTRACE?0:NT2*64);
static_assert((TM==80 || TM==160) && (TN==64 || TN==128 || TN==256));
static_assert((PART==1 || PART==2 || PART==4) && (STAGES==1 || STAGES==2));
static_assert(BYTES<=101376 && NT2*64<=BASE && NT2<=512);
__global__ __launch_bounds__(NT2,MINB) void split_kernel(const __grid_constant__ Params p) {
  extern __shared__ __align__(1024) uint8_t sm[];
  const int tid=threadIdx.x, lane=tid&31, w=tid/32, part=w%PART, g=w/PART;
  const int wr=g/(TN/64), wc=g%(TN/64), tileN=p.N/256, steps=p.K/32;
  const int end=min(p.tile1,p.M/160*tileN);
  const unsigned base=sa(sm);
  auto *scratch=(unsigned*)sm;
  if(tid==0) scratch[0]=p.ctrl?ldvol(p.ctrl):0u;
  __syncthreads();
  if(scratch[0]) return;
  for(int task=p.tile0*SUB+int(blockIdx.x);task<end*SUB;task+=gridDim.x) {
    int tile=task/SUB, sub=task%SUB;
    int y=(tile/tileN)*160+(sub/(256/TN))*TM;
    int x=(tile%tileN)*256+(sub%(256/TN))*TN;
    __syncthreads();
    // Each copy is aligned. The final history exchange reuses this storage.
    #pragma unroll 1
    for(int i=tid;i<BASE/16;i+=NT2) {
      auto *src=i<AF*128 ? p.basA+(y/16)*2048+i*16 :
                            p.basB+(x/16)*2048+(i-AF*128)*16;
      reinterpret_cast<uint4*>(sm)[i]=__ldg(reinterpret_cast<const uint4*>(src));
    }
    __syncthreads();
    auto produce=[&](int s,Pair pair,unsigned dest) {
      #pragma unroll
      for(int q=0;q<REBUILD;q++) {
        int f=w+q*NW;
        if(f<F) {
          unsigned v=f<AF?pair.x:pair.y;
          unsigned plus[4],minus[4],z[4];
          LDSM(base+f*2048+(v&65535u),plus);
          LDSM(base+f*2048+(v>>16),minus);
          #pragma unroll
          for(int r=0;r<4;r++) z[r]=plus[r]+0x40404040u-minus[r];
          if(s<2 && f<AF && y/16+f==p.M/16-1) {
            unsigned mask=lane/4==7?~0u:0u;
            z[1]-=mask&p.corr[(s*4+lane%4)*2];
            z[3]-=mask&p.corr[(s*4+lane%4)*2+1];
          }
          unsigned addr=dest+f*512+lane*16;
          if(f<AF) { STS4(addr,z[0],z[1],z[2],z[3]); }
          else { STS4(addr,z[0],z[2],z[1],z[3]); }
        }
      }
    };
    int acc[5][JN][4]={};
    unsigned roll[16]={};
    unsigned *hist=(unsigned*)(sm+HIST);
    produce(0,ldpair(p.pairs+lane),base+BASE);
    Pair cur=ldpair(p.pairs+32+lane);
    __syncthreads();
    #pragma unroll 1
    for(int s0=0;s0<steps;s0+=4) {
      #pragma unroll
      for(int h=0;h<4;h++) {
        int s=s0+h;
        unsigned row=base+BASE+(h%STAGES)*STAGE+lane*16;
        unsigned dst=base+BASE+((h+1)%STAGES)*STAGE;
        // The final two read-aheads use initialized pair zero. No speculative OOB load.
        Pair future=ldpair(p.pairs+((s+2<steps)?(s+2)*32:0)+lane);
        unsigned a[5][4], b[PAIR_COLS][4];
        #pragma unroll
        for(int i=0;i<5;i++) LDS4(row+(wr*5+i)*512,a[i][0],a[i][1],a[i][2],a[i][3]);
        #pragma unroll
        for(int j=0;j<PAIR_COLS;j++)
          LDS4(row+(AF+wc*4+part*PAIR_COLS+j)*512,b[j][0],b[j][1],b[j][2],b[j][3]);
        if constexpr(STAGES==1) __syncthreads();
        #pragma unroll
        for(int j=0;j<JN;j++) {
          if(j==INSERT) produce(s+1,cur,dst);
          #pragma unroll
          for(int i=0;i<5;i++) mma(acc[i][j],a[i],b[j/2]+2*(j%2));
        }
        cur=future;
        __syncthreads();
      }
      unsigned fold=0;
      #pragma unroll
      for(int i=0;i<5;i++)
        #pragma unroll
        for(int j=0;j<JN;j++)
          #pragma unroll
          for(int r=0;r<4;r++) fold^=unsigned(acc[i][j][r]);
      // A 16-entry FIFO avoids variable-index local arrays. Copy in slot order below.
      if constexpr(REGTRACE) {
        unsigned tail=pearl::rotl_xor<13>(roll[0],fold);
        #pragma unroll
        for(int j=0;j<15;j++) roll[j]=roll[j+1];
        roll[15]=tail;
      } else {
        int at=((s0>>2)&15)*NT2+tid;
        hist[at]=s0<64?fold:pearl::rotl_xor<13>(hist[at],fold);
      }
    }
    __syncthreads();
    #pragma unroll
    for(int j=0;j<16;j++) {
      int at=REGTRACE?((j+steps/4)&15):j;
      scratch[at*NT2+tid]=REGTRACE?roll[j]:hist[j*NT2+tid];
    }
    __syncthreads();
    if(part==0) {
      unsigned values[16];
      #pragma unroll
      for(int j=0;j<16;j++) {
        unsigned v=scratch[j*NT2+tid];
        #pragma unroll
        for(int k=1;k<PART;k++) v^=scratch[j*NT2+tid+k*32];
        values[j]=v;
      }
      const uint32_t group=((y/80+wr)*(p.N/64)+x/64+wc)*32+lane;
      // K780_EMIT
    }
  }
}
