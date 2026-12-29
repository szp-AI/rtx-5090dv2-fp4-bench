# R71 • Measuring the cost of counter collection

## Paired comparison

The same four sparse FP4 programs as R65 run on the same six inputs and in the same four-by-four orders. The execution plan is frozen by `plan71.py`, with SHA-256 `eec52e135fb663fd174217ea3d12b3acbca7a77b70f2473b0ad1665407951733`. The card is an RTX 5090 D v2 at its existing 400 W setting.

There are twelve preliminary launches. In each of 36 blocks the same sequence of 16 jobs runs three times. Both outer sequences run without profiling. The middle sequence uses one of the six conditions below. Each condition occurs once per input. There are 1,740 launches including 480 single-pass profiled ranges. Every launch checks the guard regions and the complete reference output. The last four conditions collect the executed Tensor count, totaling 384 such ranges.

| Condition | Additional measurements in the middle sequence |
|---|---|
| off | None throughout the triple |
| E | Elapsed SM cycles |
| EAT | E, active SM cycles and executed Tensor instructions |
| EATRW | EAT, eligible warp count and active warp count |
| EATRB | EAT, eligible warp count and CTA barrier wait count |
| EATRI | EAT, eligible warp count and issue-active SM cycles |

Rates use 70,093,866,270,720 logical sparse operations per job, including implicit zeros. They use the same FP4 inputs and FP32 accumulation in every condition. Kernel event time and synchronized host wall time are reported separately. Profile construction, postprocessing and final verification are outside these two intervals. This experiment cannot establish a sustained rate.

For each condition divide the middle duration by the arithmetic mean of its two flanks, using sums over 96 matched positions. Divide that ratio by the corresponding ratio with profiling off. The rightmost column counts the inputs with adjusted ratios over 1 when this calculation is repeated by input. The off block is in a different time interval. These comparisons cannot eliminate time drift or establish a unique mechanism.

## Observations

| Condition | Event TOPS, outer | Event TOPS, middle | Event duration change | Adjusted event change | Adjusted wall change | Inputs slower after adjustment, event and wall |
|---|---:|---:|---:|---:|---:|---:|
| off | 2304.44 | 2306.24 | -0.078% | 0.000% | 0.000% | reference |
| E | 2305.76 | 2230.61 | 3.369% | 3.450% | 3.535% | 6/6 and 6/6 |
| EAT | 2304.94 | 2258.79 | 2.043% | 2.123% | 2.172% | 6/6 and 6/6 |
| EATRW | 2304.63 | 2257.97 | 2.067% | 2.146% | 2.191% | 6/6 and 6/6 |
| EATRB | 2306.02 | 2250.85 | 2.451% | 2.531% | 2.615% | 6/6 and 6/6 |
| EATRI | 2304.91 | 2256.30 | 2.154% | 2.234% | 2.305% | 6/6 and 6/6 |

All five measured conditions had a longer adjusted middle duration on every input under both clocks. The elapsed-only condition had the largest aggregate change. More requested counters did not reliably predict a larger change. The observed cost is much smaller than the improvement required to reach 3,352 sustained TOPS.

- The four-repetition split gave a median event duration gap of 0.197% across 312 plain cells and 3.565% across 120 profiled cells. Two of the profiled cells tied across the split.
- In the 96 cells with T readings, the slower half had higher T/A in 96 cells and lower elapsed cycles per SM per event microsecond in 96. By host time the corresponding counts were 95 and 95. There was one event split tie in these 96 cells. Pooled slower-half changes under event ranking were 5.490% for T/A, -1.120% for A/E and -7.528% for E per SM per event microsecond.
- All 24 barrier comparisons were zero on both sides. The relative change is undefined for these zero denominators. In the issue-active condition the pooled change in I/T was 0.000913%.
- The earlier R65 capture was reconstructed separately. The slower pair had lower math pipe throttle waits per Tensor instruction in 24/24 matched cells, with median change -5.2745%. Its pooled I/T change was 0.001241%. These two R65 contrasts also hold under host-time ranking. None of these counters identifies the underlying traffic or control policy.
- The 7,269,580,800 FP32 words matched. The 384 measured ranges with a Tensor count each reported 2,139,095,040 executed instructions. Their sum was 821,412,495,360. Maximum observed temperature was 51 degrees Celsius. The largest internal gap was 315.128 ms. A single retry passed. Driver energy readings had no independent calibration.

Capture SHA-256 is `287f117a0387f84a983e52d8f1ce74b092722f57f6e125f8ef6731ed3e0e42dc`.

The rank splits sort four repetitions of a program at a single input and condition, with slot order resolving ties. The faster two and slower two are compared as sums. This is a descriptive, outcome-selected split. The gap is defined as the ratio of the two sums of times minus one. Aggregated ratios give different weights to different cells. Both orderings and all ties are recorded in `halves71.json`. The profiling conditions changed between R65 and R71. The earlier M condition counted math pipeline throttle waits. R71 uses the label B for waits at a CTA barrier. Neither is a measure of total stalls.

## Interpreting the counters

With a fixed Tensor instruction count T, active cycles A, elapsed cycles E, and time t in microseconds, the product of T/A, A/E and E/(170 t) equals T/(170 t). Multiplying by 170 and by 32,768 logical operations per instruction and dividing by one million reconstructs the event TOPS. The three factors share denominators. Their changes do not isolate causal contributions. The last ratio is a comparison of two timing domains and has no independent clock calibration. Issue-active cycles cover other instructions as well. The metric definitions follow the NVIDIA Nsight Compute Profiling Guide and the CUPTI range profiler.

## Replay

Use the unchanged branch and run these offline commands at its root.

```text
python -I -B r71/verify71.py
node --permission --allow-fs-read=. r71/independent71.cjs r71/capture71.json.gz r71/analysis71.json
node --permission --allow-fs-read=. r71/halves71.cjs
node --permission --allow-fs-read=. r71/synthetic71.cjs --test | python -I -B r71/test71.py
node --permission --allow-fs-read=. r71/synthetic71.cjs --test | node --permission --allow-fs-read=. r71/independent71.cjs --test
```

The two synthetic exercises contain no measurements. `run71.py` is included as collection source. Device collection requires the pinned compiler, R65-compatible numerical fixtures and profiler helper, supported local CUPTI binaries, counter access and an idle compatible Windows GPU. No executables or machine identifiers are included. The offline checks do not require these dependencies.
