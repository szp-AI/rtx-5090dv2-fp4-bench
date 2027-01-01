# R115 · One FP4 duration trial with a joint event-order check

Use this runner for the R107 family and any eligible R113 return policy. This update retains the R107 inputs, queue, admission threshold, work count and moving-window tests. It adds a mandatory six-event check to every device pilot and duration trial, including ordinary kernels. No new device result is reported here.

## Why the order check matters

A long queue can pass per-row duration checks and still be impossible on three serial CUDA streams. We replayed the real R74 pilot (2,048 results) and duration (58,944 results) against the recorded six-event witnesses. Both admit a joint assignment. The earlier measured duration score is unchanged.

As a regression test we used the R107 synthetic generator for 86,096 results, kept the download at 0.55 ms, and used 43,048 waits each of 0.4 and 31 ms from upload end to compute start. The order of the waits and the corresponding total event spans are the only differences. The two R107 synthetic reviews have identical aggregate checks and both meet their hypothetical duration predicate. All timing records, screen placeholders, pilot references, energy readings and page records in that example are artificial. The live review rejects the synthetic kind.

| Synthetic order | Conflicting triples / 86,094 | Joint check at 1 part per thousand | Sensitivity at 10 parts per thousand |
|---|---:|---:|---:|
| Large waits together, then short waits | 0 | Fits | Fits |
| Alternating, large wait first | 43,047 | Misses deadline by 8.320429794 ms | Misses by 7.372151940 ms |

The check uses six device event positions per job. They delimit upload, compute and download. The model includes adjacent intervals, the overall span, each stream's previous endpoint, the earliest host upload and deferred download times, and the host completion deadline. Times are integer picoseconds. For a reported interval d in nanoseconds, use bounds max(0, 999d − 2,000,000) and 1001d + 2,000,000 in picoseconds. The wider sensitivity band gives no admission credit. For each standalone triple we drop the next job's later download enqueue requirement at the right edge. A conflict with that relaxation already rules out the sequence. A triple count alone cannot certify a queue.

Python uses the R74 difference constraints solver. Node uses the independent longest simple paths on a six-node cycle. Each requires a full compatible assignment, computes a digest of the earliest witness and reports the smallest remaining slack. This is a necessary consistency check under a specified error model. It cannot authenticate a device run by itself.

### Last download

The original queue issues the last download after its decision to stop adding jobs. We now require that decision as an additional lower bound on the last download. In a separate 2,048-job synthetic pilot, the last copy takes 550 microseconds. Moving only the decision from 690 to 90 microseconds before receipt keeps the earlier checks satisfied but violates the new one. The miss is 457.45 microseconds at the primary tolerance and 452.5 microseconds at the wider tolerance. The earlier R74 measured pilot and duration still pass the strengthened check.

### Returning into reused memory

In 58 six-slot reuses across 64 R107 rehearsal results, 46 descriptor regions of 18,360 bytes still matched their previous contents. The longest equal output spans were 26 bytes in six places across five pairs. Python and JavaScript independently regenerated those positions from the public synthetic decks. This observation only covers the rehearsal positions.

Before each final download the host now fills both receiving areas with the bitwise complement of that job's independent reference and input, including guards. All 1,877,077,504 destination bytes in the 64 rehearsals differed from the target after the fill. The CPU tests also reject 34 omission and state errors. A complete transfer of correct bytes from a different source producing the same values remains indistinguishable. The device output body starts with 0x70 while retaining the per-job guard pattern. Wall time charges all filling, verification and drain work. The R114 intermediate fill is separate.

## Selection and accounting

- Supply every completed eligible study and its dependencies. R106 and R113 must include the exact same R105 validation file and agree on capacity. R96 and R93 use R97. The original R107 catalog has 38 kernel configurations. Four R113 choices use the identical 31-launch R106 carry kernel with different ordered returns. There are 20 distinct device images in all.
- A study must pass its own screen. The R113 winner must beat all four controls under all three timing measures. The 114 scheduled contrasts use the conservative allowance of 120. The 95 out of 144 bound presumes independent fair current assignments under the null. Timing records cannot prove randomness.
- Rank each advancing candidate by the largest of the three 48-job totals, then wall total, launch count, study number and label. Only the first candidate may use the shared pilot. Do not run an extra R107 pilot or switch candidates after observing the result. An exclusive file in the first deck directory records each acquisition before queue entry. An interrupted acquisition consumes that phase.
- R113 returns remain on the compute stream inside the event interval. Each of six slots has a separate pinned destination. Rotation is the zero-based job index modulo 30. Host guards and the R114 fill are installed before queue entry. The ordered writer checks and resets the entire scheduled area against the independent final reference before adding a receipt. Every consume interval must lie after the final comparison and before the signature timestamp for that job. A slot cannot be recycled early.
- The elapsed interval includes all jobs and the drain. Neither copies nor host work add any FP4 operations. The 2,048-job pilot still has to exceed 2,311.7824 wall TOPS with valid monitoring. Duration stops on the first 16-job boundary at or after 1,800 s. Report full-duration and every-origin 1,800 s verdicts separately. Strict acceptance requires both at 3,352 TOPS. Continue to distinguish short peaks, event timing and wall throughput.
- R112 sampling coverage still applies. The observer cannot identify a transient error between reads or an incorrect copy with identical bytes. The saved data include receipt counts and timing of successful comparisons. Post-run replay cannot recover the original device memory or prove that every physical transfer took place.

## CPU evidence

Four real host rehearsals use only the first 32 positions from each deck. Each checks 64 full results. In total they cover 1,069,547,520 final words including repetitions, and 10,947,133,440 intermediate bytes across 34,560 simulated transfers. The same 64 inputs are reused for each fold. These timings include generation of the emulated response. They do not measure PCIe or GPU throughput.

| Strips per boundary | 64-job host queue ms | Sum of check and reset ms |
|---:|---:|---:|
| 0 | 1034.4939 | 4.3511 |
| 1 | 1299.3431 | 48.9310 |
| 3 | 1839.3286 | 134.9989 |
| 6 | 2858.3446 | 326.5494 |

A call recorder checks 7,440 typed launch requests, 32,400 intermediate reads and 1,680 rejection cases without calling a CUDA function. Synthetic routing tests cover both a legacy winner and a reader winner, slow pilots, a linked duration and corrupted receipts. Python and Node separately reject 83 and 88 negative cases.

## Reproduction

Use sibling revisions and the R107 manifests. Commands below run without opening a GPU.

```
python -I -B -S r115/order115.py --verify
node --permission --allow-fs-read=. r115/order115.cjs
python -I -B -S r115/audit115.py --verify
node --permission --allow-fs-read=. r115/check115.cjs --policy
python -I -B -S r115/mock115.py
python -I -B r115/memory115.py
node --permission --allow-fs-read=. r115/memory115.cjs
python -I -B -S r115/test115.py
python -I -B -S r115/test115.py --pipe | node --permission --allow-fs-read=. r115/check115.cjs --pipe
python -I -B -S r115/rehearse115.py A/expected.bin B/expected.bin
node --permission --allow-fs-read=. r115/rehearse115.cjs A/expected.bin B/expected.bin
```

The optional native-host rerun uses `memory115.py --actual A/expected.bin B/expected.bin ENGINE`, where ENGINE is the local R40 CPU library directory.

For a new measurement, first use `route115.py` with the R107 screen arguments and any `--r113 SCREEN`. Stop if no option advances. The host rehearsal accepts `--label tap0`, `tap1`, `tap3` or `tap6` and requires the pinned build from R114. Device mode derives the variant from the screened data. It inherits the R107 hardware and environment checks. Use `run115.py` with the same positional files, engine, screen files and cache as R107, plus `--library PATH` for a reader. A duration also needs the accepted `--pilot FILE`. Supply a fresh output path each time. There is no automatic device invocation.

For post-run validation use `run115.py A/expected.bin B/expected.bin --audit FILE --emit` with the screen arguments and any pilot. Pipe the result to `node r115/check115.cjs --audit A/expected.bin B/expected.bin FILE [PILOT] [STUDY FILE ...]`. Each study number precedes its file. Study 93 has three ordered files. The two implementations independently reconstruct the job sequence, presealed packet digests, admission decision, event feasibility, receipt charges and all supported moving intervals.
