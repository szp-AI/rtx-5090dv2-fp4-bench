# R78 • Changing capacity in the same compiled kernel

On one RTX 5090 D v2 at its existing 400 W limit, reducing the driver-reported c8x64 capacity from six to three blocks per SM decreased unprofiled compute wall throughput by 9.158%. This comparison uses 29 KiB versus 14 KiB of dynamic shared memory per block. The lower-capacity run lost on all six inputs, all four turns and all sixteen absolute slots when grouped separately. No program passed the advance rule.

## Design

The device code for the three c8x64 variants is byte-identical before loading. Its SHA-256 is `2db95ed9545f9e23bb32b359f81d4d9579b3120a9b397e50bbcf523ce8fbc8a2`. All three submit 1,020 blocks of 256 threads and use 40 registers per thread. Only the launch reservation changes. The kernel does not use this additional allocation. A fourth reference, q0, is a separate program with 510 blocks of 128 threads. The card has 170 SMs. At three blocks per SM only half the c8x64 grid fits simultaneously. The reference has different work per warp, so its measured number of active warps should not be interpreted as a target for c8x64.

There are 12 initial launches and 48 groups of three 16-job sequences. All sequences in a group use the same input and order. Only the middle sequence can collect counters. For each of six inputs, the four turns make every program occupy every slot exactly once under each measurement condition. Within groups of four all ordered pairs of distinct programs appear once across the four subgroups. At each subgroup position, all 24 permutations occur once across the 24 groups of each condition. The off/on pair order alternates. The plan digest is `a3515fed23d1b6fca87d856360d76028964ab8004d10a7b62ae662e9f282426e`.

## Results

| Variant | Reserved KiB | Max blocks / SM | Max warps / SM | Observed W / A | A / E | Tensor / A | Unprofiled wall TOPS | Unprofiled event TOPS | Profiled event TOPS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| q0 | 0 | 3 | 12 | 9.954 | 0.96703 | 0.16046 | 2298.115 | 2299.729 | 2153.597 |
| free | 0 | 6 | 48 | 37.121 | 0.95291 | 0.16212 | 2295.162 | 2296.647 | 2109.251 |
| level | 14 | 6 | 48 | 37.094 | 0.95019 | 0.16095 | 2292.992 | 2294.656 | 2109.955 |
| half | 29 | 3 | 24 | 21.360 | 0.87457 | 0.16045 | 2082.994 | 2084.405 | 1952.261 |

W is the accumulated active-warp count over cycles, A is active SM cycles and E is elapsed SM cycles. W / A is a pooled active-cycle mean during counter collection. It is not a capacity measurement. The 384 profiled ranges each have exactly 2,139,095,040 executed Tensor instructions, measured in a single pass with the same five metrics. Per-variant results use 480 ordinary and 96 profiled launches. All 9,676,062,720 32-bit results and the guard regions were checked across 2,316 launches.

| Throughput change | Main wall | Inner wall | Event |
|---|---:|---:|---:|
| 29 vs 14 KiB, all unprofiled | -9.1582% | -9.1594% | -9.1626% |
| 29 vs 14 KiB, groups with no collection | -9.2280% | -9.2282% | -9.2333% |
| 29 vs 14 KiB, unprofiled middle in those groups | -9.2331% | -9.2350% | -9.2447% |
| 29 vs 14 KiB, both flanks around collection | -9.0534% | -9.0558% | -9.0564% |
| 29 vs 14 KiB, profiled middle | -7.4664% | -7.4701% | -7.4738% |
| 14 vs 0 KiB, all unprofiled | -0.0946% | -0.0943% | -0.0867% |

The main wall begins before recording the first event. The inner clock starts just after submitting that event. Both stop after synchronization. Neither includes the output comparison. Extra shared memory can also change the cache partition and other conditions. These data support a performance comparison for this workload and cannot identify an exclusive cause. The counter-instrumented results are shown separately. The event totals changed under profiling.

## Decision and replay

The advance rule compares each c8x64 setting with q0 using all unprofiled jobs and the subset of fully unprofiled groups, each on three clocks. Each comparison requires 2,311.7824 TOPS, a speed ratio of at least 1.02244, wins on at least five inputs and all four turns, and a ratio above unity after omitting any single input, turn or slot. No duration claim follows from this diagnostic.

The maximum internal power reading gap was 364.129 ms. Peak temperature was 50 °C. Out of 417 paired checks, 0 used just the first handle and 1 just the second. Both query the same provider. Software power and cumulative energy passed the consistency check. They do not establish outlet consumption.

Keep the prior release directories alongside this one. The scripts below run offline.

```text
python -I -B verify78.py
node check78.cjs
python -I -B test78.py --pipe | node check78.cjs --pipe
```

The test script exercises synthetic launch order and timing changes, counter corruption, missing ranges and isolated speedups.
