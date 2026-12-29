# R72 • One output, fourteen block configurations

This test preserves the same sparse FP4 arithmetic and the same 4,177,920 FP32 output words per launch. The computations are performed by 2,040 warps. Each job credits 70,093,866,270,720 logical sparse operations, with implicit zero positions included and a multiply-add counted as two. The device was an RTX 5090 D v2 with the original 400 W limit.

- The unmodified q0 control launches 510 blocks of 128 threads. A second fixed program places three of those tiles into each of 170 blocks of 384 threads, writing the same output layout. This tests whether grouping the work into larger blocks makes one job faster.
- The flexible program places 1, 2, 3, 4, 6 or 12 warps in a block. Variants labeled p disable the markers. Variants labeled m use the same machine image and record clocks around the work. The diagnostic path uses a pair of block synchronizations. The profiler is off. No marked run is eligible for selection.
- Each scheduling cycle has 42 initial checks or warmups and 588 scored launches. Each configuration appears once per group, once in every position of a 14-group round, and seven times at each of the six scoring inputs across the three rounds. Every ordered pair of distinct configurations occurs as a within-group transition once per round. The schedule was fixed before measurement.
- All rows check every output word, guard regions and the layout. Both input arrays for all nine inputs are checked again at the end. Disassembly checks cover the matrix loop, fragment routing, the number of writes, and the location of clock and barrier operations. The original q0 binary digest is preserved.

## First measurement retained and excluded from selection

The first capture comprised 630 launches and 2,632,089,600 word checks. The wall interval between the first and last checks was 21.0334659 seconds. The software energy comparison requires the ratio of cumulative energy to integrated power to be between 0.95 and 1.05 throughout the allowed endpoint ranges, for both integration methods. The cumulative reading exceeded the trapezoidal estimate by 5.6970% to 5.6988% and the right-endpoint estimate by 5.1304% to 5.1322%. This failed the original rule despite adequate time coverage. Numerical verification alone does not qualify this result. See `capture72.json.gz` and `analysis72.json`. The first measurement was neither cropped nor included in the second score.

## Longer replication

The second plan was fixed after observing that mismatch. It applies the same schedule three consecutive times within one supervised observation. Each cycle repeats all warmups and checks. The energy comparison uses the whole interval with the unchanged 5% tolerance. Timing is reviewed for each schedule and for their pooled data. A candidate must meet the screen on both event and host clocks in every round, every copy and their aggregate. Each comparison requires 2,311.7824 TOPS or more, a ratio to q0 of at least 1.02244, at least five input wins and a positive gain after omitting any input. Numerical checks, client monitoring, maximum sensor gaps and energy consistency must hold as well. There is no duration verdict.

All 1,890 launches in the second capture completed the numerical checks on 7,896,268,800 words, including the 126 initial checks and warmups. The table gives the rate of each configuration over its 126 scored launches. The three copies use the same input order. Treat these as repeated measurements of six distinct scoring inputs. No rows are dropped.

| Condition | Event TOPS | Wall TOPS | With checks TOPS | Wall vs q0 | Inputs faster | Wall TOPS by copy |
|---|---:|---:|---:|---:|---:|---|
| q0 | 2304.87 | 2303.92 | 2103.97 | base | — | 2306.10 / 2302.37 / 2303.30 |
| fused | 2306.77 | 2305.78 | 2028.18 | 0.0807% | 6/6 | 2304.61 / 2306.30 / 2306.44 |
| p1 | 2307.24 | 2306.28 | 2114.64 | 0.1024% | 6/6 | 2306.30 / 2305.41 / 2307.13 |
| p2 | 2304.99 | 2304.11 | 2034.55 | 0.0080% | 4/6 | 2303.03 / 2305.58 / 2303.70 |
| p3 | 2305.99 | 2305.05 | 2040.13 | 0.0488% | 5/6 | 2306.09 / 2303.60 / 2305.45 |
| p4 | 2305.30 | 2304.40 | 2064.37 | 0.0207% | 4/6 | 2304.25 / 2306.09 / 2302.86 |
| p6 | 2304.99 | 2303.85 | 2058.48 | -0.0030% | 2/6 | 2303.14 / 2304.00 / 2304.42 |
| p12 | 2305.62 | 2304.66 | 2070.86 | 0.0322% | 3/6 | 2305.07 / 2306.08 / 2302.84 |
| m1 | 2305.19 | 2304.23 | 1940.02 | 0.0135% | 3/6 | 2305.09 / 2303.71 / 2303.90 |
| m2 | 2304.99 | 2303.90 | 2039.76 | -0.0011% | 3/6 | 2303.18 / 2303.98 / 2304.52 |
| m3 | 2305.91 | 2304.95 | 2061.19 | 0.0447% | 5/6 | 2303.68 / 2304.76 / 2306.42 |
| m4 | 2304.93 | 2303.89 | 2062.03 | -0.0013% | 3/6 | 2304.70 / 2302.35 / 2304.63 |
| m6 | 2304.79 | 2303.80 | 2071.57 | -0.0051% | 3/6 | 2303.73 / 2302.21 / 2305.47 |
| m12 | 2304.49 | 2303.61 | 1972.83 | -0.0136% | 4/6 | 2304.83 / 2303.65 / 2302.35 |

The fastest new unmarked condition by pooled wall time was p1 at 2306.28 TOPS (0.1024% compared to q0). No condition qualified for further testing under this rule. This comparison is limited to the short screening workload.

The observation spans 63.371620 s. Peak reported temperature was 51 °C. The longest internal sample gap was 334.814 ms. Cumulative energy differed from the two power integrals by 2.9797% to 2.9804% (trapezoidal) and 2.8099% to 2.8105% (right endpoints). The comparison passed. Timing eligibility was true. No external meter was used.

| Marked | Active blocks per SM, maximum | Unequal placement | Unresolved | Wall over 32 ms, equal / unequal | Weighted median kHz on equal runs |
|---|---:|---:|---:|---:|---:|
| m1 | 12 | 0 | 0 | 0 / 0 | 2897446.5 |
| m2 | 6 | 0 | 0 | 0 / 0 | 2897545.5 |
| m3 | 4 | 0 | 0 | 0 / 0 | 2897839.0 |
| m4 | 3 | 0 | 0 | 0 / 0 | 2897452.5 |
| m6 | 2 | 0 | 0 | 0 / 0 | 2897791.0 |
| m12 | 1 | 0 | 0 | 0 / 0 | 2897646.5 |

The capacity column is the driver’s occupancy estimate for the compiled program and block size. The placement counts describe work assigned over each launch. They do not establish simultaneous residency. The split at 32 ms is descriptive only.

### Reading the diagnostic columns

Markers use a block leader to read the SM position, global timer, SM cycle counter and position again at both ends, with synchronization around the work. Only differences and aggregate placement counts are stored. Checks for migration do not rule out movement between observations. Shared identifiers need not be contiguous. The weighted value in kHz is the sum of cycle differences times one million divided by the sum of nanosecond differences for a single launch, rounded down. It combines timing domains and is not a calibrated clock reading. Span runs from the first recorded start to the last recorded finish. The marker intervals exclude some submission and completion work. The diagnostic runs include their own synchronization and storage overhead.

Each five-value distribution stores count, minimum, twice the conventional median, maximum and sum. The selection uses only the ordinary wall and event times. The third time includes input preparation on device, guard checks, readback, monitoring, output and marker validation within each launch. None includes all input initialization or final process exit. Compare rates only with a matching denominator.

### Offline replay

Use the adjacent published releases and run these commands from the branch root. No GPU API is needed for verification.

```text
python -I -B r72/verify72.py
python -I -B r72/test72.py
node --permission --allow-fs-read=. r72/independent72.cjs
python -I -B r72/test72.py --pipe | node --permission --allow-fs-read=. r72/independent72.cjs --synthetic
python -I -B r72/test72.py --triple | node --permission --allow-fs-read=. r72/independent72.cjs --triple
```

The additional `--buffers` tests require NumPy and exercise synthetic time and position data only. The collection sources require the original pinned Windows build tools, numerical data and an idle compatible device. The archived results contain no native executables, raw device timestamps, or machine or account identifiers.
