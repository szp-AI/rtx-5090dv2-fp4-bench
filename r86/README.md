# R86 • Check the physical sparse FP4 layout before timed trials

All nine synthetic cases for the upcoming eight-fragment comparison have valid paired 4:8 support in physical K128. Their two permuted K64 planes preserve both matrices and have 2:4 support in A. Direct K128 multiplication and the sum of the two K64 products reproduced all **37,601,280 FP32 words**. The separate scalar implementation checked all nine full outputs from the packed bytes. No CUDA launch or performance measurement was part of this check.

## Why grouping matters

The NVIDIA PTX ISA section on sparse warp-level matrix multiply, for E2M1 with K128, specifies sparse pairs within groups of eight along K. Each metadata nibble selects two distinct ordered pair positions from four. A mask selecting pairs 0 and 1 produces the following legal pattern of stored values and zeros.

```text
physical K128     a b c d 0 0 0 0
reordered K64     a c 0 0 b d 0 0
```

The permutation within each eight is 0, 2, 4, 6, 1, 3, 5, 7. Apply it to both operands. Splitting at the 64-element boundary then preserves each dot product. Grouping physical K128 values in fours before reordering would flag **6,278,656 of 18,800,640** quartets. None of these is a violation of the paired 4:8 rule.

| What was counted | Per input | Nine cases |
|---|---:|---:|
| Physical eight-element groups | 1,044,480 | 9,400,320 |
| Reordered four-element groups | 2,088,960 | 18,800,640 |
| Checked output positions | 4,177,920 | 37,601,280 |

The layout case uses six equally frequent masks and both scales. Its 696,320 flagged physical quartets split evenly between empty and full. The other eight cases have different mask counts. The short case exercises all nonzero E2M1 encodings. The other eight use 32,768 repeats with two products per repeat. This evidence applies to the case fingerprints in [inputs86.json](inputs86.json). It does not reinterpret previous timings or certify unrelated workloads.

## Independent reconstruction

- The NumPy program regenerates the fixed inputs with [R60](../r60), reads each column from the lane fragments and restores K128 and the K64 halves separately. It compares E2M1 codes including sign, validates metadata, scales and padding, and checks both matrix products.
- The Node program starts at each lane register and writes out the coordinates it owns. It checks unique coverage, reassembles both physical matrices and computes every dot product with scalar integer arithmetic in half units. The scale and repeat multiplier are applied once before comparing the entire FP32 buffer digest. This is a mathematical check on inputs and reference outputs. It is independent of device decoding and scheduling.
- The two negative test programs reject 1,116 and 130 deliberately damaged cases. They include zero and negative zero in stored A, altered padding, mask, scale and result bits.

## Run the checks

From this directory the following checks require no NumPy or GPU. They rebuild each descriptor buffer, bind it to the stored input digest and recompute counts from the six mask codes. The Node summary prints a scalar count of zero in this mode.

```powershell
python -I -B -S layout86.py --verify
node layout86.cjs
node test86.cjs
```

The full path uses Python with NumPy and a compatible little-endian Node runtime. Supply the original R36 reference folder containing the three files checked by R60 and a new scratch directory. The scratch files are deterministic synthetic inputs. They are unnecessary for the compact checks.

```powershell
python -I -B test86.py
python -I -B layout86.py --regenerate $reference $scratch
node layout86.cjs $scratch
```

The full Node result must include a scalar count of 37,601,280. Neither program needs local mining logs, accounts, a network service, a CUDA toolkit or device access.
