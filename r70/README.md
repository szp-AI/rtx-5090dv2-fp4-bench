# R70 • Overlap, input guards and complete readback

A short, matched test of a transport change on one RTX 5090 D v2 at the existing 400 W setting. All four configurations use the same q0 sparse FP4 program and the same FP32 accumulation. See `method70.json` for the selection rule and order fixed before device collection.

## What changes

| Mode | Upload and output preparation | When the return transfer enters its stream |
|---|---|---|
| base | Fill on device, copy only payload | After submitting this computation |
| late | Fill on device, copy only payload | After submitting the next computation |
| copy | Copy a padded packet and a prepared fill from page-locked memory | After submitting this computation |
| both | Copy both prepared buffers | After submitting the next computation |

There is one computation stream and one stream in each transfer direction, six slots, at most three jobs waiting for the return, and a flush at the end of every segment. A deferred transfer waits on its own completion event. The host can reuse a slot only after its receipt finishes. Every return contains the input, output and all four guard regions. All timings use unmodified work.

- Four 16-job warm segments, then eight blocks of four modes. Each scored block replays the same 48 distinct inputs in each mode. Across the run, 400 distinct precommitted input and output pairs appear four times each. The order balances positions and adjacent modes within each half. The halves use different inputs.
- Each job checks all 4,177,920 output words, both input and output guard pairs and the input echo. Five ordered readers and one writer validate the receipt chain in groups of 16. Independent Node.js replay checks the committed digests, schedule, event order, monitoring, arithmetic and decisions. A digest cannot prove physical execution.
- One score uses the sum of eight complete segment durations per mode. This includes reader and writer startup and closure, host encoding and reference, device work, transfers, verification and the closing observation. It excludes setup before the segments and gaps between them. Event TOPS counts only time between kernel events. A third statistic uses the 47 intervals between successive observed returns in each segment. Event intervals on different streams can overlap or include waits.
- Count 70,093,866,270,720 logical operations per job. The convention credits the structurally zero positions of a 2:4 sparse product and counts a multiply-add as two operations. An operation count is independent of the PRL share metric.

## Measurements

The scored portion spans 48.412557 seconds including the gaps. All 1,600 jobs, including warmups, passed all checks on 6,684,672,000 FP32 output words. The source capture has SHA-256 `6fb115218b21f3e0f5455c6b80eae25ada7f19bb3a731967a88694e324a91990`.

| Mode | Segment TOPS | Kernel TOPS | Return interval TOPS | First half gain | Second half gain | Total gain | Wins vs base | Lowest gain with one block omitted |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| base | 2209.514 | 2305.959 | 2239.248 | 0.000% | 0.000% | 0.000% | control | 0.000% |
| late | 2264.834 | 2297.327 | 2297.002 | 2.309% | 2.699% | 2.504% | 8/8 | 2.300% |
| copy | 2194.023 | 2305.735 | 2222.743 | -0.961% | -0.440% | -0.701% | 1/8 | -0.899% |
| both | 2264.193 | 2297.500 | 2297.153 | 2.272% | 2.677% | 2.475% | 8/8 | 2.268% |

The delayed return passed both with and without the padded upload. In the late-only arm the measured kernel rate fell slightly. The improved segment rate came with shorter gaps between completed returns. Across 376 within-segment intervals, subtracting the corresponding kernel event time from the return interval averaged 905.18 microseconds for base and 1.74 for late. This difference can be negative on individual jobs and includes overlap, host scheduling and timer error. It is not an estimate of pure transfer latency. The copy-only arm did not qualify.

The monitor recorded 282 primary samples and a maximum indicated temperature of 50 degrees Celsius. For the interval bounded by the enclosing cumulative-energy reads, the indicated average lies between 367.63597 W and 367.64085 W. There was no independent meter. The 400 W setting was kept throughout. No continuous verdict follows from this short comparison.

## Offline review

Use an unmodified branch checkout with adjacent R40, R60, R61, R64 and R65 dependencies. From the branch root run the following. The offline commands use the Python standard library and Node.js.

```text
python -I -B r70/verify70.py
python -I -B r70/test70.py
node --permission --allow-fs-read=. r70/independent70.cjs
python -I -B r70/test70.py --pipe | node --permission --allow-fs-read=. r70/independent70.cjs --test
```

`testbed70.py` is the collection source. It requires a locally verified Windows R40 engine and precommitted synthetic manifest. The device path also needs the pinned compiler, driver, monitor and an idle compatible card. No executables, personal data, credentials, pool or miner files are included here. `fixtures70.json` carries only digests for the synthetic inputs. The raw observations use relative time.

Record columns in each segment are listed in order below. All times are in nanoseconds.

1. Start of preparation, inputs ready, compute submitted, reference ready, readback submitted.
2. Return observed, comparison complete, receipt ready.
3. Upload event interval, upload to compute, compute event interval, compute to download, download event interval, entire stream span.

The independent checks use integer operation counts and cumulative timing. A mode advances only with greater than 1% gain overall and in both halves, at least six wins out of eight matched blocks and a positive gain after omitting any one block. This screen cannot establish continuous performance.
