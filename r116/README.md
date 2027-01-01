# R116 · Locating a wrong K32 operand panel before screening

This is an additional synthetic correctness suite. There is no new device throughput. The device program and the original R105 cases remain unchanged.

## One-panel replacements

The R101 probe family has four K32 positions and seven independent symbol probes per position. The 28 packed inputs have only seven distinct output pairs before tagging. We considered all 28 × 27 × 510 replacements of one entire operand panel by the same panel number of a different input while keeping the original metadata. The following counts are deterministic matches between ideal reference outputs. They are not physical failure rates.

| Sign pattern on B | All missed / 385,560 | Missed with the same symbol probe / 42,840 | Minimum differing words with metadata held fixed |
|---|---:|---:|---:|
| None | 44,632 | 42,840 | 0 |
| Alternate two position bits between panels | 15,176 | 14,280 | 0 |
| Alternate two position bits between columns | 448 | 0 | 0 |
| Repeat five input-number bits across columns | 0 | 0 | 1,536 |
| Walsh signs across columns | 0 | 0 | 4,096 |

For label i from 0 to 27, the last scheme flips B column j when the population count of i AND j is odd. The 64 columns contain two identical 32-column sign patterns. Every pair of labels agrees in 32 columns and differs in 32 columns. The implementation changes only the signs of nonzero B codes, including both reordered representations. It keeps zero nibbles, masks, scaling, left operand and magnitude bounds intact.

The unsigned-by-column integer output before rescaling has form 42(a − 4) + 7b + δ, with 0 ≤ a < 8, 0 ≤ b < 6 and δ in {−3, −2, −1, 1, 2, 3}. With metadata fixed, changing the column sign changes the nonzero residue modulo seven. Equal signs permit equality only if both coordinate symbols match. Hence checking the two symbol vectors suffices for a fixed-sign match.

Even if a replacement also supplies different valid metadata from this family, each row has a fixed nonzero residue before its column signs. Equality in an agreeing column would require equal residues. Equality in a disagreeing column would require opposite residues. Both cannot hold in the same row. For Walsh signs at least 32 of 64 columns in each of 128 rows therefore disagree. This argument only covers the specified whole-panel substitutions. Arbitrary partial writes, mixed operand sources, an incorrect operation with identical bytes and simultaneous compensating faults need other controls.

## Added device test vectors

- Python decodes the K128 and both reordered K64 representations. JavaScript constructs packed words independently and uses the sparse products directly. Both verify all 467,927,040 reference words for the five-bit and Walsh designs together.
- The 28 Walsh inputs occupy logical positions 44 through 71 after the original R105 positions. The proposed additional schedule comprises 224 short and full controls on four programs, 112 nonzero initial-value tests, and 199 observed steps of six mixed carry chains. Its 535 results contain 2,235,187,200 FP32 words. The independent integer and floating-point references agree.
- A complete execution of both schedules would require 2,078 final results, 784 signed initial reads, 5,166 launches and 144 final input transfers. The extra checks earn zero operations. No measurement is inferred from their cost.

## Two different stale-state hazards

A modeled extra FP32 addition of the value with byte pattern 0x96 in the first accumulation rounded away for every output in all 502 old and 118 new zero-start carry trials. With body byte 0x70 all 620 trials detect that modeled offset. This is a single round-to-nearest CPU model. The actual GPU instruction order remains a separate validation question. Keep the outer canaries independent of the body fill.

Reusing the host destination without refreshing it is a separate risk. When the last successful return remains, the entire next expected result can already be present in 232 of 1,543 old positions and 168 of 535 new ones. Across all 672 old signed transitions the maxima of equal bytes were 4,817,043 before the initial C read and 9,158,844 before the final read. The additional 112 transitions can reach 9,158,844 in both positions. These maxima apply only to the enumerated sequences. Each transfer needs its own fresh complement of the expected bytes and guards. A single fill before both reads does not suffice.

## Offline replay

Use the sibling revisions with Python, NumPy and Node. The Node checks independently reconstruct both wire patterns, all supplemental results and signed byte overlaps. The FP32 offset injection is performed in Python.

```
python -I -B r116/columns116.py --verify
node --permission --allow-fs-read=. r116/columns116.cjs
python -I -B r116/probe116.py --verify
node --permission --allow-fs-read=. r116/probe116.cjs
python -I -B r116/seed116.py --verify
node --permission --allow-fs-read=. r116/seed116.cjs
```
