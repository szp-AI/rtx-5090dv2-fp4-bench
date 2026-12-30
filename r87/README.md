# R87 • Timing order for the eight-arm FP4 screen

**Offline design test.** Six candidates and two controls can be compared with 64 launches per input and width. The revised arrangement deliberately repeats two-launch histories. It needs the accompanying adjustment. Taking its raw means alone can make order bias worse.

## Counterexample

The earlier eight-arm plan had all directed neighboring pairs once within rows. Every interior position in its eight rows had a different ordered pair of preceding labels. An arbitrary cost for each such pair can account for every interior time, leaving the treatment differences unidentified within an input.

The stress test assigns the eight arms identical underlying performance and changes timing by at most 1 ms according to earlier labels. Each of the 18 candidate and width combinations gets its **own** adversarial example. These are deterministic examples, neither an estimate of real device bias nor false-selection probabilities. The same simulated shift is applied to all three clocks.

| Timing variation | Old order passing raw filters | Revised order passing raw filters | Largest absolute adjusted difference, revised |
|---|---:|---:|---:|
| Previous label | 0 of 18 | 4 of 18 | 0 ns |
| Previous label, input-specific | 0 of 18 | 18 of 18 | 0 ns |
| Two preceding labels | 5 of 18 | 18 of 18 | 0 ns |
| Two preceding labels, input-specific | 18 of 18 | 18 of 18 | 0 ns |

A separate 1 ms positive delay was applied to each individual launch position in the old plan. None of the 6,912 checks could beat both controls by the required ratio. The repeated-history problem is distinct from this single delay.

## Prespecified comparison

Each group has eight rows of eight labels. Its first row uses offsets **0, 2, 3, 4, 5, 7, 1, 6**. Increment every value by the row number modulo eight. A rotation and odd stride independently relabel treatments in each group. All labels occur once per row and once per column.

Retain all 64 launches in the original raw analysis. For the additional analysis use columns 2 through 7, with zero-based positions. Their two predecessors always come from the same row. Sixteen ordered histories each appear three times. Fit one model per input, launch width and clock. It allows an additive effect for each row, column, joint two-label history and current treatment. It allows the nuisance effects to change completely across input groups, launch widths and clocks.

Out of 5,040 normalized cyclic layouts, the numerical search found 144 with all seven treatment differences estimable and every fitted leverage strictly below one. Among these it minimizes worst pairwise variance under independent errors of equal variance, then peak absolute weight, sum of absolute weights and the first-row offsets. The numerical search rounds the three objective values to ten decimals. Four layouts tie on the first objective. This is a restricted search, with no claim to optimality outside the family or under autocorrelated errors.

The selected layout has nuisance rank 27 and total rank 34. [The exact certificate](certificate87.json) provides an integer left inverse scaled by 103,776. Multiplying in the opposite order gives a scaled symmetric projection. All 28 pairwise differences survive each of the 48 single deletions. All 1,128 two-position residual principal minors are positive, so deleting any two observations leaves the fitted matrix at full column rank. Seventy-two coefficient checks also compare the deletion formulas against direct rational refits.

To qualify for a separate confirmation run a candidate must meet **all existing raw filters** and the following extra requirement on the same five or more of the six inputs.

* For each control and all three clocks, the estimated saving must be at least 650,000 ns. This is a screening margin near the raw ratio requirement at the simulated 30.5 ms baseline.
* Every estimate after dropping one or two of the 48 interior timings must remain positive, rounded down to whole nanoseconds.
* The analysis records five numbers for each contrast. They are the full estimate, the lowest single and double deletion results, then the highest single and double deletion results. Each compares control minus candidate.

If at most two interior observations are damaged in a group and the additive model holds exactly on all others, at least one checked fit excludes every damaged point. This protects against declaring a positive saving when the undamaged effect is zero under that model. Arbitrary time trends, longer memory, interactions between history and current treatment, and repeated correlated noise remain possible. Adjusted differences do not replace measured times, infer sustained performance, or establish causality.

## Reproduction

Run in this directory. The numerical search uses NumPy. The other Python checks use the standard library. Node checks the identities with integer arithmetic and independently recomputes every timing fixture.

```powershell
python -I -B screen87.py --verify
python -I -B -S proof87.py --verify
node score87.cjs
python -I -B -S stress87.py --verify
python -I -B -S stress87.py --pipe | node stress87.cjs
```

The seven directed examples cover an exact tie, a real simulated 0.9 ms change, two isolated disruptions, four favorable inputs, the 649,999 ns and 650,000 ns boundary, and disagreement between timing clocks. Only the 0.9 ms and inclusive threshold examples pass the extra rule. No code here operates a GPU or a mining application.
