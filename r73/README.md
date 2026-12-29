# R73 • Replicating delayed readback on held-out data

The earlier R70 comparison found that submitting the return transfer after queuing the next computation reduced the time between completed jobs. Here the independent variable is the submission schedule. The single q0 device image and numerical work are unchanged. Power, clock and driver settings were preserved. The card was an RTX 5090 D v2 at its existing 400 W setting.

## Matched observations

| Configuration | First run TOPS | Second run TOPS | Pooled segment TOPS | Kernel event TOPS | Gain over paired controls | Wins out of 8 | Lowest gain omitting one block |
|---|---:|---:|---:|---:|---:|---:|---:|
| base | 2232.304 | 2232.654 | 2232.479 | 2305.669 | control | control | control |
| aa | 2231.740 | 2232.732 | 2232.236 | 2305.424 | control | control | control |
| late | 2284.848 | 2284.919 | 2284.883 | 2297.325 | 2.353% | 8 | 2.340% |
| both | 2284.722 | 2280.298 | 2282.508 | 2297.201 | 2.247% | 8 | 2.222% |

The two nominal controls invoke exactly the same immediate schedule, including the same device-side fills. Their summed-time ratio minus one was -0.0253% for the first run and 0.0035% for the second. Both delayed configurations beat both controls separately in all eight comparisons. The chosen mode was **late**. Its gains against the mean of the two controls were 2.3668% and 2.3391%. The two runs were separate. The figures do not represent a continuous 30-minute measurement.

The pooled rate divides the total logical sparse operations by the sum of the eight complete segment times for a configuration. A segment includes the CPU input encoder, five ordered readers, reference generation, device transfers, event timing, input echo and guard checks, all FP32 comparisons and receipt checks through worker closure. Gaps between segments, device setup and the four warmups from each run are excluded from the pooled rate. The individual launch event rate excludes transport and host work. Each job represents 70,093,866,270,720 logical sparse operations. A multiply-add counts as two operations, with implicit zeros included. The transport gain is not a gain in kernel event throughput.

## Frozen design and selection rule

- Two runs, each with four 16-job warmups and four matched blocks of four 128-job segments. Data in the first and second run use the R40 and R66 synthetic sources respectively, with indices 81,920 through 82,447 inclusive. These are outside the scored ranges of R70 and R66. Every job is repeated once per configuration. All 1,056 input digests and all 1,056 output digests are distinct within their respective sets.
- Both orders balance all four positions and twelve ordered adjacencies within the blocks. The second run reverses the first run's order of blocks and the order within each block. Neither uses a new compiler or matrix implementation.
- Both delayed modes submit readback after submitting the following computation. The last item is flushed. The **both** mode also transfers a filled output buffer and the padded input from page-locked memory. The **late** mode retains device-side fills and a smaller upload.
- The larger of the two control times divided by the smaller must be at most 1.01 on each run and in aggregate. Both power comparisons must pass. A candidate must exceed 1% improvement on each run and in aggregate, win at least six of eight matched blocks, and preserve a positive gain under every leave-one-block-out comparison. A win compares candidate time against the arithmetic mean of the two controls.
- Prefer the largest minimum gain across runs. With a difference of at most 0.5 percentage points, prefer **late**, which requires less upload traffic. No threshold is evaluated on rounded values. These are screening rules, without a claim of random assignment or significance.

## Validation and scope

The two captures contain 4,224 jobs and 17,647,534,080 checked FP32 output words, including warmups. Both input echoes and output values were checked across all jobs. All 4,096 scored jobs remained in the comparison. The maximum temperatures were 51 and 52 degrees Celsius. Each run recorded 330 primary power samples. The two reconstructions of energy were consistent with the cumulative readings under the defined tolerance. No independent meter was available.

The frozen policy and synthetic pages in `fixed73.json` have SHA-256 `cbaeef4aa65fc40c2d344ed1e8136cfa0bf7dee0f49c53e3c699b1f030010527`. The local original manifests are bound to R40 and R66. The public pages are sufficient to reconstruct the corresponding per-segment receipt digests. Offline replay checks their internal consistency. Direct comparison to the full precommitted tables requires the two original manifest files. No claim is made about independent observation of the physical run.

Use the complete branch. The following replay from its root is offline and needs Python and Node.js.

```text
python -I -B r73/verify73.py
python -I -B r73/test73.py
node --permission --allow-fs-read=. r73/independent73.cjs
python -I -B r73/test73.py --pipe | node --permission --allow-fs-read=. r73/independent73.cjs --test
```

The optional `--binding` mode of the independent checker takes the two original synthetic manifests in R40 then R66 order. In the local offline bundle these are `host/expected.bin` and `streamcheck66/expected.bin`. Device collection uses the verified R40 engine, the R70 transfer code, a local pinned compiler and the guarded Windows setup. No executable binaries, identifying device data, private conversations, or mining records are included in this release.
