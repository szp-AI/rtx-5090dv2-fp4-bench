# R114 · Checking the returned strips in a long FP4 run

These are CPU-only measurements and verification fixtures. There is no GPU speed claim. They apply to the two synthetic R107 decks with the R112 ordered strip schedule. All previous reservations of pilot and duration positions remain in effect.

## Why the receiver can start before the final value exists

Only two fixed rows of 64 signed weights per deck are used. For each half of a panel the R40 oracle takes a signed Walsh coefficient, a row sign, a column sign and a power-of-two scale. All 17 possible absolute coefficients across the four rows are odd and at most 41. The final value is the signed coefficient times 16,384. At step j from 1 through 30 it is the same coefficient times four times floor(4096 j / 31). These integers and their power-of-two rescalings are exact in FP32. The scheduled copies observe the first 30 boundaries in the 31-call carry chain.

Across those 34 signed possibilities and both marker bytes, 14 byte values never occur anywhere in a valid prefix. The first is 0x11. This gives an initial fill independent of the input position and of any observed device result. It detects a byte left untouched in a scheduled destination, provided the buffer was initialized or reset after its last use. The same argument fails over the larger set of all odd magnitudes below 128. Do not use this token for other datasets without recomputing the domain. Each destination has two additional host-only 16 KiB sentinels.

The local AVX-512F consumer validates every scheduled byte against the independently generated CPU reference, checks sentinels, and resets the body to 0x11 in the same pass. A mismatch fails the job. Final words, input identity and guards still require separate checks. No credit can be given for any receiver time or for extra copies. A device trial must include stream work, all concurrent CPU checks, queue turnover and the drain in elapsed time.

## Rehearsal measurements

The 64 rehearsal positions are 0 to 31 of each R107 input deck in groups of 16. The four folds rotate in balanced order and vector-first versus NumPy-first alternates every four jobs. Both methods see a fresh copy of the same expected bytes in ordinary host memory. Timings include validation and reset only. Preparation, page scans before and after, and reconstruction of the fixture are outside this small measurement. Host load and caches can affect these figures. Pinned memory, PCIe, CUDA and an actual device producer were absent.

| Strips at each boundary | Bytes per result | Vector median ms | NumPy median ms | Vector p95 ms | Vector faster / pairs |
|---:|---:|---:|---:|---:|---:|
| 0 | 983040 | 0.0430 | 0.1473 | 0.0693 | 64 / 64 |
| 1 | 17694720 | 0.8354 | 1.9999 | 1.1570 | 64 / 64 |
| 3 | 51118080 | 2.28065 | 5.1575 | 3.4228 | 64 / 64 |
| 6 | 101253120 | 4.04395 | 10.21345 | 6.9380 | 64 / 64 |

Each method checked 10,947,133,440 returned bytes. The independent Node replay reconstructs all 803,335,680 input bytes, 267,386,880 final words and the 256 prefix digests directly from integer seeds, sparse encoding, signs and Walsh spectra. It also reaggregates the raw CPU timing samples. The native tests exercise all 120 rotation and fold pairs over 5,131,468,800 bytes, 61 omissions and 99 other failures.

A deliberately repeated fixture has period 34, which divides the strip length of 139,264 words. All its strips match even at an incorrect rotation. The test preserves this false negative and then phases each strip separately for the negative cases. Identical bytes remain indistinguishable and unobserved transient faults remain possible. See R112 for coverage.

## Offline replay

Run from the release root with the frozen sibling revisions.

```
python -I -B -S r114/alphabet114.py --verify
python -I -B -S r114/bench114.py --verify
node --permission --allow-fs-read=. r114/check114.cjs
```

For an optional local build on the measured Windows x64 target, Zig 0.14.1 compiled the checker with the following flags. No library is distributed. Review your own output before giving its SHA-256 to the synthetic test. Build hashes can vary with toolchain, file names and paths. The measurement wrapper uses the frozen build digest.

```
zig cc -std=c17 -march=znver4 -O3 -g0 -fno-fast-math -Wall -Wextra -Werror -shared r114/consume114.c -o consume114a.dll
python -I -B r114/test114.py consume114a.dll --sha <reviewed-build-sha256>
```

To compare against your own verified R107 expected files, add `--decks A/expected.bin B/expected.bin` to the Python timing replay. A fresh measurement requires the corresponding R40 host engine, both decks and a separate clean directory with neither timing output file present. Never overwrite a previous measurement.
