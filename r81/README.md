# R81 · How much can eliminating gaps help this particular FP4 run?

This offline check reuses both R74 captures. It changes no score. The fixed 400 W run completed 58,944 jobs in 1,800.4570287 s, giving **2294.758 TOPS** including the output checks. The sum of the recorded compute-event intervals is 1,799.066084303 s. Their nominal difference from the full time is 1.390944397 s.

Even in the broadest timing model checked here, removing *all* time outside the compute events while keeping the modeled time inside them unchanged would give at most **2319.883 TOPS**. The compute intervals would still have to shrink by at least 30.791% to reach 3352. This bound applies only to this fixed work and model. It cannot exclude a faster implementation.

## Recorded timing and monitoring

In the continuous run, 40 of 58,943 successive signed receipt intervals exceeded 100 ms. Every such interval contained either the delay between the two parts of a monitoring recheck (38) or the wait before a fallback query (2). No other signed interval contained one of these holds. The one primary-only query did not trigger a fallback wait. The longest remaining signature interval was 44.7986 ms. The sum of the 40 signed intervals was 4.6673448 s. The holds themselves totaled 3.7479703 s. Some of the computation could run concurrently with them.

Each full monitoring call started before the previous signature, after the previous host return. Receipt signing has a separate worker. A return is the host timestamp taken after waiting for a download. In no case should an entire hold, return interval or signing interval be deducted from the score.

The timing windows below are different. Numbers use the broadest model of ±(1% of the measured duration + 2 μs) per event duration.

* **Three-job host windows.** For a long signature interval ending at zero-based index j, use the return for j−1 through the host launch boundary for j+3. The queue can fit only the compute intervals for j, j+1 and j+2 in that time. Subtract their three upper durations from the window. The 40 nonoverlapping windows give a total of at least 1.15363410365 s outside computation. Replacing the ends with the latest possible preceding compute end and earliest possible subsequent compute start raises this to 1.196322428 s.
* **Literal signed receipt intervals.** Up to four compute intervals can intersect one such interval. They give a conservative range of 0.974739–1.914373 s outside computation. Applying the same clipping to only the actual hold intervals gives 0.530214–1.449575 s. Both results use a lower bound on occupied time from necessary intersections, and two upper bounds from possible intersections and per-event duration caps. The clipped ranges are not claimed tight.
* **Complete run.** Below, each minimum and maximum is attained by a checked time assignment within the stated model. Its bounds include startup, drain and final verification. They do not identify unique real timestamps or establish that monitoring caused the gaps.

## Sharp bounds for the entire run

| Relative allowance plus 2 μs | Minimum outside (s) | Maximum outside (s) | TOPS with only the shortest feasible compute total |
|---|---:|---:|---:|
| 0% | 1.273056 | 1.508832 | 2296.683 |
| 0.1% | 1.257761 | 3.307898 | 2298.982 |
| 0.5% | 1.242671 | 10.504163 | 2308.224 |
| 1% | 1.224139 | 19.499493 | 2319.883 |

The tolerances are sensitivity assumptions, without a probability or accuracy guarantee. One event pair bounds a computation, which may include time without arithmetic. Other activity can overlap. The analysis constrains event intervals and does not measure hardware utilization directly.

### Certificate

For each job, take the six ordered device-event times for upload, compute and download. Apply both sides of all five adjacent durations and the whole-span duration. Lower duration limits are clipped to zero. Operations on each stream keep their order. The upload begins no earlier than its host boundary. A delayed download begins no earlier than the next job's launch-return timestamp, or the final reference timestamp at the end. Its completion is no later than the host return. These are the same constraints as in R74. The ps integer unit just represents the tolerance arithmetic exactly.

Forward propagation gives earliest event times. Reversing time and the rows gives latest event times. Let A[i] be the latest end of compute i, B[k] the earliest start of compute k and U[j] the upper limit on each compute duration, tightened using the other four durations and the full span. Add a start sentinel before job 0 and an end sentinel after the final job.

For i < k, the amount outside computation from the end of i to the start of k is at least

```text
B[k] − A[i] − sum(U[j] for i < j < k).
```

The intervals for ordered index pairs may share an anchor, and otherwise must not overlap. Their positive deficits add. A prefix sum and a running maximum select a disjoint sequence in linear time. The verifier checks each reported pair and its deficit without trusting that selection algorithm. In the 1% case the proof uses the 40 interior pairs plus two endpoints.

The independent upper bound on time outside computation is the total span less the sum of the individually tightened minimum compute durations. The programs construct schedules for both extremes and check the value of the objective, the duration bounds, the constraints from the host and all cross-job edges. A gap between a certificate and a constructed schedule fails the check. No general claim about attaining these bounds for other workloads is required.

## Offline replay

Keep R74 and its pinned dependencies next to this directory. Neither implementation opens a GPU context or queries any device. The Python version propagates inequalities around each six-event loop. The Node version evaluates the two simple paths for each endpoint pair. Both hash the reconstructed sequences of six integers per job. The prior earliest-assignment digests must also match R74.

```text
python -I -B timing81.py --verify
node check81.cjs
python -I -B test81.py
python -I -B test81.py --pipe | node test81.cjs
```

The small integer tests enumerate 2,395 feasible schedules across 113 cases and reject 22 infeasible cases. Nine additional checks cover invalid times, ordered streams and invalid tolerances. The Node tests reject 1,131 changes or inconsistent constraints.
