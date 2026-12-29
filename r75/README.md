# R75 • Measuring both sides of block synchronization

This diagnostic uses a single RTX 5090 D v2 with its existing 400 W setting. R69 observed occasional long batches and uneven placement when using block markers. Here the same program can record clocks, synchronize, do both, or do neither. The two controls q0 and aa have the same code. Comparisons of timing probes with and without a block barrier isolate the observed difference under this instrumentation.

## Work

The device executed 900 kernel launches for 600 batches, including 24 layout and warm-up batches. Each batch computes four distinct outputs. All 10,027,008,000 32-bit results and guard regions were checked. All eight input sets were read back before and after testing. There were 864 scored launches in 576 batches. Each treatment used 48 scored batches across four rounds, with matched inputs and balanced positions in groups of twelve.

| Variant | Warps per block | Launches per batch | Compute wall TOPS | Event TOPS | With batch checks TOPS | Batches over 127 ms |
|---|---:|---:|---:|---:|---:|---:|
| q0 | 4 | 4 | 2294.714 | 2295.243 | 2023.060 | 0 |
| aa | 4 | 4 | 2293.825 | 2294.370 | 2017.576 | 0 |
| p2 | 2 | 1 | 2259.256 | 2259.784 | 1940.900 | 10 |
| d2 | 2 | 1 | 2265.194 | 2265.771 | 2041.785 | 8 |
| u2 | 2 | 1 | 2271.955 | 2272.574 | 2013.422 | 6 |
| s2 | 2 | 1 | 2240.788 | 2241.524 | 1967.523 | 15 |
| t2 | 2 | 1 | 2264.622 | 2265.351 | 2004.889 | 8 |
| b2 | 2 | 1 | 2256.954 | 2257.563 | 1997.698 | 10 |
| u4 | 4 | 1 | 2252.169 | 2252.894 | 2043.911 | 11 |
| s4 | 4 | 1 | 2263.823 | 2264.443 | 2040.291 | 8 |
| t4 | 4 | 1 | 2264.545 | 2265.306 | 1977.620 | 8 |
| b4 | 4 | 1 | 2279.502 | 2280.329 | 1974.156 | 4 |

- q0 and aa execute four ordinary launches. The older p2 and d2 execute one combined launch without and with endpoint markers.
- The eight new variants use a single 132-register image, `fc230ffa1ae6c671661a86043e1b5a2155c3034ad063044239c4deddb74d207e`. The number indicates warps per block. The letter u means no probes, s means synchronization only, t means timers only, b means both. The clock reads occur on all lanes on both sides of each optional barrier. One lane per warp stores the results. Two barriers on the unrecorded path cover the synchronization-only case.
- “With batch checks” includes the checks within each batch. Only the separate descriptive value 2002.842 TOPS spans the full scored region across conditions. These heterogeneous short measurements do not test the half-hour requirement.

## Pairing and time spans

| Treatment vs control | Wall speed change | Wins out of 48 | Rounds won out of 4 | Inputs won out of 6 | Event speed change |
|---|---:|---:|---:|---:|---:|
| aa vs q0 | -0.0387% | 24 | 1 | 3 | -0.0380% |
| s2 vs u2 | -1.3718% | 21 | 0 | 1 | -1.3663% |
| s4 vs u4 | 0.5175% | 25 | 2 | 3 | 0.5126% |
| b2 vs t2 | -0.3386% | 16 | 2 | 2 | -0.3438% |
| b4 vs t4 | 0.6605% | 25 | 4 | 5 | 0.6632% |
| t2 vs u2 | -0.3228% | 26 | 1 | 2 | -0.3178% |
| t4 vs u4 | 0.5495% | 30 | 3 | 6 | 0.5509% |
| b2 vs s2 | 0.7214% | 28 | 3 | 4 | 0.7155% |
| b4 vs s4 | 0.6926% | 27 | 3 | 4 | 0.7016% |

| Probe | Warps with usable cycle data | Entry mean ns | Exit mean ns | Entry mean cycles | Exit mean cycles | Negative common overlaps, entry / exit |
|---|---:|---:|---:|---:|---:|---:|
| t2 | 391,680 | 7.40 | 20.75 | 21.42 | 60.14 | 827 / 181,380 |
| b2 | 391,680 | 6.77 | 20.62 | 19.49 | 59.87 | 1,334 / 179,262 |
| t4 | 391,680 | 7.76 | 22.45 | 21.88 | 65.17 | 3,399 / 97,165 |
| b4 | 391,680 | 6.85 | 20.60 | 19.78 | 59.89 | 4,026 / 96,729 |

The compiled instruction sequence places two location reads between the first clock read and the conditional barrier, including a location read from the next source-level sample. The next timer and clock instructions still follow the barrier. The first and final location observations bracket the pair. The individual location reads therefore do not each bracket their intended source-level timestamps.

A negative common overlap means that at least one warp finished its bracket before the last warp started its bracket. Each bracket includes the two reads and scheduling effects. The mean over warps cannot be added to obtain time lost by the complete grid. Clock differences use only blocks with usable local readings. Global timer data use relative times. Absolute timestamps and physical location identifiers are omitted.

## Placement

| Marker | Resolved placement out of 48 | Uneven batches | Long and uneven | Long with any resolved placement | Last finish on a unit with excess assignments |
|---|---:|---:|---:|---:|---:|
| d2 | 48 | 8 | 8 | 8 | 8 |
| t2 | 48 | 8 | 8 | 8 | 8 |
| b2 | 48 | 10 | 10 | 10 | 10 |
| t4 | 48 | 8 | 8 | 8 | 8 |
| b4 | 48 | 4 | 4 | 4 | 4 |

Placement refers to the number of blocks observed on each processing unit over a launch. It does not give simultaneous residency. Even matching locations at every observation cannot exclude migration between observations. The 127 ms diagnostic boundary comes from earlier work. Measured markers can change scheduling, so placement findings apply only to the recorded variants.

## What changed in long batches

The 240 scored marked batches split cleanly in this run. All 38 uneven batches exceeded 127 ms and all 202 balanced ones fell below it. The slowest balanced batch took 124.5189 ms. The fastest uneven batch took 127.8072 ms. In every uneven batch, the final marker came from a unit assigned a maximum number of blocks. The same classification holds when the scored data are grouped by variant, input or round. Some subgroups have no uneven cases. A descriptive threshold sweep from 122 to 133 ms appears in `placement75.json`. Thresholds of 125, 126 and 127 ms each give zero disagreements. This post-run check is sensitive to the workload and timing conditions.

For each uneven batch, compute the difference from the last finish among units at or below the expected assignment to the last finish overall. The median was 9.9292 ms and their sum was 370.2877 ms. If these differences vanished with the same completed work and everything else fixed, pooled compute wall throughput for these marked batches would change from 2266.140 to 2294.756 TOPS, a 1.263% change. This illustrative subtraction cannot predict what redistributing the work would do to other units or infer the behavior of unmarked runs.

**A clock bracket cannot be read as a direct measure of barrier wait.** For b2 at exit, 179,262 of 195,840 blocks had no common intersection of the per-warp clock brackets. For b4 it was 96,729 of 97,920. Both variants contain `BAR.SYNC.DEFER_BLOCKING` between the inspected timer instructions. Observing this instruction in the compiled order alone does not establish that all warps had arrived before their second timestamps. The observations do not demonstrate failure of the programming model's synchronization guarantees. A follow-up needs an actual inter-warp data dependency across the barrier.

## Offline checks

Keep the earlier directories alongside this one. The release verifier checks every file digest. Both readers reconstruct the saved compressed evidence, decode the packed relative observations and recompute the timing comparisons. The two engine queries use separate handles to the same provider. Out of 317 paired observations, 0 used just the first result and 0 just the second. The maximum internal gap was 390.887 ms and the observed peak temperature was 51 °C. Power readings are driver estimates.

```text
python -I -B verify75.py
python -I -B test75.py
node check75.cjs
python -I -B placement75.py --verify
node placement75.cjs
python -I -B test75.py --pipe | node check75.cjs --pipe
```

The generated cases exercise position changes, invalid boundaries and timing records. None enters the measured tables. The optional `--buffers` checks in `test75.py` use NumPy.
