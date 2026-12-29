# R74 • One uninterrupted run with delayed readback

The q0 program on one RTX 5090 D v2 completed **58,944 jobs in 1800.4570287 s**, including all worker startup, submission, transfer, checking, final receipt creation and worker shutdown. The sustained rate was **2294.758 sparse FP4 TOPS**. The board retained its existing 400 W setting. The target of 3,352 TOPS was missed over the measured interval. These are synthetic matrix operations with FP32 accumulation. No mining throughput is inferred.

| Measurement | Seconds | Complete jobs | Checked 32-bit results | Wall TOPS | Kernel event TOPS |
|---|---:|---:|---:|---:|---:|
| Eligibility run | 62.5504401 | 2,048 | 8,556,380,160 | 2294.984 | 2297.156 |
| Duration run | 1800.4570287 | 58,944 | 246,263,316,480 | 2294.758 | 2296.532 |

Only the duration run determines the result. R73 selected the submission schedule before this trial. Each job contributes 70,093,866,270,720 dense-equivalent operations under the sparse 2:4 convention, counting multiply and add separately. Each job's 4,177,920 results were checked along with the guard regions. All results had to match exactly. The q0 image digest is `65bf366cb274aedc80b4b7b8f6f62bcff6f2bbea27cff1831dff7c6a8e651f30`.

## Time accounting

The R66 duration baseline averaged 2241.403 TOPS. The observed change in complete-job rate is 2.3804%. R66 and R74 ran at different times on different inputs. Use the within-session controls in R70 and R73 to evaluate the readback change.

| Mean per job | R66, ms | R74, ms |
|---|---:|---:|
| Full elapsed time | 31.272313 | 30.545213 |
| Device event | 30.415039 | 30.521615 |
| Difference | 0.857274 | 0.023598 |

Some work overlaps the event. The difference includes every uncovered cost and both clocks' measurement errors. It cannot be assigned to the return transfer alone. The target allows 20.911058 ms per job. Repeating the fastest single kernel event (30.338593 ms) with zero other cost would give 2310.386 TOPS. This is a counterfactual based on one program and one sample.

## Completion rules

- Six reusable slots support three launches in flight. Each return request follows submission of the next computation. The final job is drained separately. The timer starts before the worker pool opens. It stops after verification, shutdown, final receipt digests and the last guard call. Compilation, reference manifest preflight, device setup, idle qualification and serialization of the evidence file fall outside this interval.
- The two disjoint pilot and duration schedules are in `policy74.json`. The duration schedule offers 99,744 unique inputs. New submissions stop at the first group boundary observed at or after 1,800 s. Every submitted job must be received in order. All time through shutdown is charged. A pilot receipt digest binds the long run to its eligibility test.
- Exactly 1,800 s would require 86,079 jobs, or 86,080 in complete groups of 16. The actual elapsed time requires **86,101** jobs before rounding to groups. 58,929 ordered receipts were present before 1,800 s. The remaining 15 arrived in the final 457.0287 ms. The full denominator includes the tail.

All complete windows starting at integer milliseconds are scanned. The left endpoint is included and the right endpoint is excluded. Credit is assigned when each ordered receipt is written.

| Width, s | Starts | Minimum TOPS | Maximum TOPS | Starts at target |
|---:|---:|---:|---:|---:|
| 1 | 1,799,458 | 2032.722 | 2453.285 | 0 |
| 10 | 1,790,458 | 2271.041 | 2313.098 | 0 |
| 60 | 1,740,458 | 2289.733 | 2300.247 | 0 |
| 300 | 1,500,458 | 2293.705 | 2296.509 | 0 |
| 900 | 900,458 | 2294.406 | 2295.185 | 0 |
| 1800 | 458 | 2294.756 | 2294.795 | 0 |

`intervals74.json` also splits the first 1,800 s into thirty non-overlapping minutes and repeats selected scans after deferring all sixteen credits to the last receipt in each group. Sliding starts overlap heavily and must not be counted as independent trials.

## Additional stream consistency test

This supplementary diagnostic was devised during the run. It does not change the prespecified acceptance rule. Each job contributes six event positions, before and after upload, computation and download. Each of five consecutive differences and the complete span may vary by a fixed 2 µs plus the listed fraction of that measurement. These are sensitivity assumptions. No timing accuracy is asserted.

Each upload starts after the host prepares its input. A download cannot start before the following launch is submitted, with a separate rule for the last job. All three streams retain their own order across every job and group boundary. The last event in the job must be no later than the host's return from its wait.

For a job, the adjacent interval constraints and the complete span form a six-node ring. The unknown event times have lower bounds from the host and preceding streams. Python propagates all lower and upper constraints. Node.js directly compares the two paths from each lower bound to each event. If the ring is consistent these give the componentwise earliest solution. A later schedule can only raise each next stream's lower bound. Induction gives a feasibility test on the full run. The two implementations compare digests of every constructed time in integer picoseconds. This is a choice of units for exact arithmetic. It does not imply picosecond measurements.

| Additional allowance | Pilot feasible | Duration feasible | Duration time outside kernel events, ms |
|---:|---|---|---:|
| 0.0% | Yes | Yes | 1273.056 to 1508.832 |
| 0.1% | Yes | Yes | 0.000 to 3307.898 |
| 0.5% | Yes | Yes | 0.000 to 10504.163 |
| 1.0% | Yes | Yes | 0.000 to 19499.493 |

The last column subtracts the range of summed kernel durations from full elapsed time, clipped at zero. These bounds can be loose. A feasible schedule demonstrates compatibility with observations. It does not recover the physical event timestamps or prove that the GPU was busy throughout.

## Coverage and limitations

Both Windows query handles see the same provider. They are primed separately. The merged reading keeps the larger valid value per engine and retains invalid flags. Both queries missing or consecutive one-sided fallbacks invalidate the run. There were 8,478 paired polls, 1 first-only and 2 second-only. The maximum internal sensor gap was 320.0546 ms. Peaks were 383.249 W and 54 °C. The driver energy increments bracket 381.736 to 381.776 W for the full duration assuming a monotone counter. The power-integral consistency test passed. These driver readings cannot certify power at the outlet or exclude activity between samples.

## Offline replay

Keep the earlier releases as sibling directories. Run the following from this directory with a recent Python 3 and Node.js.

```text
python -I -B verify74.py
python -I -B intervals74.py --verify
python -I -B test74.py
node check74.cjs
node intervals74.cjs
python -I -B streams74.py --test
python -I -B streams74.py --verify
node streams74.cjs
```

The catalog orders bounded pieces of the original compressed captures and authenticates each piece and their reconstruction against the recorded digests. The data contain relative times and sanitized numerical telemetry. The public checks recompute time, order, monitoring and target decisions. For complete expected-receipt reconstruction supply both numerical reference manifests to `verify74.py` and `check74.cjs`, in the R40 then R66 order. The expected file digests are `0fad038244540010589cc32f3c7e6511112baef706eaf1a3dec37a84390e2f39` and `f261658574d89569f1da88e3dc94a2ed90aea4a45bef56168f05e0fa4d082344`. These checks cannot replay physical execution. `simulated74.py` and `simulated74.cjs` create and check synthetic boundary cases only.
