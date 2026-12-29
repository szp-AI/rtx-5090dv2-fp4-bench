# R82 • Eight sparse FP4 fragments per warp

**Offline result.** The 1,680 optimized traversal representatives produced 232 distinct loop instruction texts. All of them still had at least one update within four matrix instructions of the previous update to the same accumulator. The initial sweep of compiler settings included schedules with a constant distance of eight. Six candidates were chosen to test on hardware. These are compilation and data-flow results only. No throughput or stability claim follows from them.

## Constant work

The program uses the K128 sparse FP4 operation from [R61](../r61) with FP32 accumulation. Every warp computes eight 16 × 8 fragments. A panel contains 128 × 64 outputs. Every full job uses 510 panels, 4,080 warps, 65,536 iterations and 2,139,095,040 warp matrix instructions. Each job has 4,177,920 output words and credits 70,093,866,270,720 logical sparse operations, counting a multiply and an addition separately and including implicit zeros. The one-round layout check executes only two K128 steps.

The same image supports 2,040 blocks of 64 threads, 1,020 of 128, or 510 of 256. All three layouts assign 24 warps per SM if distributed uniformly on 170 SMs. The 80-register variants require 61,440 registers per SM by simple multiplication. Real allocation and simultaneous activity still need direct checks. The included sources contain no device launches or clock-setting calls.

## Which orders were tried

1. The 96 baseline builds cross two rectangle shapes, three source orders, four unroll counts, two launch bounds and two compiler optimization levels. The 48 distinct source texts each use both optimization levels. All 96 have distinct loop text and compiled image digests.
2. For each shape there are 8! = 40,320 orders. Numbering the first distinct row and column zero and each newly encountered one in increasing order leaves 840 representatives. Each represents exactly 48 ways to rename the rows and columns. The scan compiled these representatives at optimization level 3, unroll 32 and launch bounds (256,3). Register assignment may be affected by label changes. Only the representatives were compiled in this sweep.
3. The 1,680 builds contain 430,080 static matrix instructions at 441,840 total loop positions. The union with the 96 baseline builds contains 323 loop texts. A text identity covers all loop mnemonics and operands, including the branch offset. Binary hashes cover the entire image.

| Rectangle | Orders | Images | Loop texts | Minimum matrix spacing | Adjacent B count |
|---|---:|---:|---:|---:|---:|
| 2 × 4 | 840 | 168 | 81 | 4 | 0 to 62 |
| 4 × 2 | 840 | 153 | 151 | 2 | 0 to 192 |

## Selection before device timing

For each rectangle the low and high variants maximize the change in adjacent B use among matched groups. Grouping requires equal register count, non-matrix count, A adjacency, renames, minimum and maximum matrix spacing, number of spacings below five and below eight, total absolute and squared deviations from eight, minimum spacing in all instruction positions and non-B hint totals. Tie breaking is explicit in [choose82.py](choose82.py). Matched summaries do not isolate all code differences. A reuse hint does not prove an actual cache hit.

The e variants are optimization-level-1 contrasts with a constant spacing of eight matrix instructions. Within this subset of the first sweep at unroll 32 and launch bounds (256,3), the most adjacent B uses win, followed by fewer loop instructions, fewer registers and the earlier catalog index. Single-digit routes use zero-based row-major fragment numbers. All six loop texts differ.

| Candidate | Zero-based index | Source order | Registers | Non-matrix positions | Adjacent A / B | B reuse hints | Min spacing | Spacings ≤4 |
|---|---|---|---:|---:|---:|---:|---:|---:|
| m2e | base 26 | 04512673 | 74 | 8 | 64 / 128 | 127 | 8 | 0 |
| m2h | path 21 | 01237564 | 80 | 6 | 192 / 62 | 62 | 4 | 1 |
| m2l | path 0 | 01234567 | 80 | 6 | 192 / 0 | 0 | 4 | 1 |
| m4e | base 74 | 02467531 | 76 | 10 | 32 / 192 | 191 | 8 | 0 |
| m4h | path 954 | 01357246 | 80 | 8 | 32 / 192 | 191 | 2 | 4 |
| m4l | path 888 | 01256347 | 80 | 8 | 32 / 0 | 0 | 2 | 4 |

## Reproduction

Use this directory with the sealed R60 and R61 directories beside it. The checks below require Python 3.11+ and Node 22+ with no device work.

```text
python -I -B -S choose82.py --verify
python -I -B -S test82.py
node check82.cjs
node test82.cjs
```

The Python and Node checks independently regenerate the source digests, numeric loop operands, register transfers, and circular spacings, including each loop wrap. Python builds the placement from warp to word. Node starts at each output word and reconstructs warp, fragment, lane and component. The two selection algorithms use grouping and direct ordered-pair comparison respectively. All baseline and traversal records are included, with numeric register operands in the compressed JSON files. The data-flow check examines the main loop. Final numerical output still requires a device run.

For compiler replay use Windows x64 and the exact NVRTC 13.2 tool set checked by R60. Replace TOOL_DIR and SCRATCH with the tool folder and a new empty working directory. Temporary compiled binaries are excluded from this release.

```text
python -I -B -S registers82.py TOOL_DIR
python -I -B -S search82.py --scan TOOL_DIR SCRATCH
python -I -B -S choose82.py --collect SCRATCH
python -I -B -S choose82.py --rebuild TOOL_DIR
```
