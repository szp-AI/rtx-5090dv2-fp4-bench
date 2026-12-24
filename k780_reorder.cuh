// SPDX-License-Identifier: ISC
// Adapted from pushsoftnow/blackwell_pearl_miner, kernels/kernel780.cu
// fd42725368988a4674278f2d8bfb3ea4f3cb4eb3. Keep maxnib() from that file.
/*
ISC License

Copyright (c) 2026 blackwell_pearl_miner contributors

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
*/
// Drop-in body inside K780_NS. Include once per variant. No host launcher.
// 0 keeps the original greedy order. 1..15 add local exchange rounds.
// Each warp reads and writes only its own aligned group of 128 Pair values.
#ifndef K780_EXCHANGES
#define K780_EXCHANGES 0
#endif
static_assert(K780_EXCHANGES >= 0 && K780_EXCHANGES <= 15, "invalid exchange count");
__global__ __launch_bounds__(128) void reorder_pairs(Pair *pairs, int k) {
  constexpr int W[4] = {10, 10, 16, 16};
  __shared__ Pair src[4][128];
  __shared__ unsigned colours[4][128];
  __shared__ unsigned char perm[4][128];
  const int w = threadIdx.x >> 5, lane = threadIdx.x & 31;
  const int blk = blockIdx.x * 4 + w;
  if (blk * 128 >= k) return;  // uniform for the entire warp, k % 128 == 0
  Pair *g = pairs + blk * 128;
  for (int c = lane; c < 128; c += 32) {
    const Pair v = g[c];
    src[w][c] = v;
    colours[w][c] = ((v.x >> 4) & 7) | (((v.x >> 20) & 7) << 8)
                  | (((v.y >> 4) & 7) << 16) | (((v.y >> 20) & 7) << 24);
  }
  __syncwarp();

  // Lanes 0..15 own one bucket each. The old bucket size IS the
  // stable within-bucket index. No per-column prefix scan is needed.
  unsigned h[4] = {}, peak[4] = {1,1,1,1}, n = 0;
  if (lane < 16) {
    constexpr unsigned mask = 0xffffu;
    for (int c = 0; c < 128; ++c) {
      const unsigned cc = colours[w][c];
      unsigned delta = 0, shift[4], next[4];
#pragma unroll
      for (int s = 0; s < 4; ++s) {
        shift[s] = 4 * ((cc >> (8*s)) & 7);
        next[s] = ((h[s] >> shift[s]) & 15) + 1;
        if (next[s] > peak[s]) delta += W[s];
      }
      const unsigned key = n == 8 ? 0xffffffffu : (delta << 8) | (n << 4) | unsigned(lane);
      if (key == __reduce_min_sync(mask, key)) {
        perm[w][8 * lane + n++] = static_cast<unsigned char>(c);
#pragma unroll
        for (int s = 0; s < 4; ++s) {
          h[s] += 1u << shift[s];
          if (next[s] > peak[s]) peak[s] = next[s];
        }
      }
    }
    // Optional: disjoint lane pairs independently test 8 exchanges.
    // Both lanes choose the same strict improvement. No across-block moves.
#if K780_EXCHANGES > 0
#pragma unroll 1
    for (int d = 1; d <= K780_EXCHANGES; ++d) {
      __syncwarp(mask);
      const int offset = lane < (lane ^ d) ? 0 : (3*d) & 7;
      int best = 0, pick = 0;
      unsigned saved[4];
#pragma unroll
      for (int s = 0; s < 4; ++s) saved[s] = h[s];
#pragma unroll 1
      for (int j = 0; j < 8; ++j) {
        const unsigned out = colours[w][perm[w][lane*8 + ((j+offset)&7)]];
        const unsigned in = __shfl_xor_sync(mask, out, d, 16);
        unsigned trial[4];
        int delta = 0;
#pragma unroll
        for (int s = 0; s < 4; ++s) {
          const unsigned del = 1u << (4 * ((out >> (8*s)) & 7));
          const unsigned add = 1u << (4 * ((in >> (8*s)) & 7));
          trial[s] = h[s] - del + add;
          delta += W[s] * (int(maxnib(trial[s])) - int(maxnib(h[s])));
        }
        const int change = delta + __shfl_xor_sync(mask, delta, d, 16);
        if (change < best) {
          best = change;
          pick = (j+offset)&7;
#pragma unroll
          for (int s = 0; s < 4; ++s) saved[s] = trial[s];
        }
      }
      const int at = 8 * lane + pick;
      const unsigned old = perm[w][at];
      const unsigned incoming = __shfl_xor_sync(mask, old, d, 16);
      if (best < 0) perm[w][at] = static_cast<unsigned char>(incoming);
#pragma unroll
      for (int s = 0; s < 4; ++s) h[s] = saved[s];
    }
#endif
  }
  __syncwarp();
  for (int j = lane; j < 128; j += 32) g[j] = src[w][perm[w][j]];
}
