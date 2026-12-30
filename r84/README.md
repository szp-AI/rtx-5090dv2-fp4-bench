# R84 • Seven products for a packed INT8 matrix workload

**Host work only.** The two formulations agree after every 128-wide step for all nine synthetic inputs. Four implementations are frozen for a later GPU comparison. Nothing here measures device speed, power, stability, valid shares or FP4 throughput.

## Cost of the arithmetic shortcut

For each of 170 independent outputs, evaluate a 160 by 256 tile across K = 65,536. In addition to all 40,960 final words, emit a 16-slot rotating history for each of 256 lanes per tile. Each update of the history depends on the **cumulative** matrix at that particular step. The test uses the original output order even though the multiplication is transposed internally.

| One full job | Direct | Seven products |
|---|---:|---:|
| Physical warp MMA instructions | 111,411,200 | 97,484,800 |
| Physical byte multiply-accumulates | 456,340,275,200 | 399,297,740,800 |
| Direct-equivalent multiply-accumulates | 456,340,275,200 | 456,340,275,200 |
| Input bytes, already packed | 346,030,080 | 346,030,080 |
| Output words | 7,659,520 | 7,659,520 |

A perfect proportional time reduction from the MMA count alone would be 12.5%. There is a substantial competing cost. The selected running seven-product loop has 500 expanded instruction positions per step, compared with 191 in its one-block-bound direct control. The count includes scalar combinations, loads and shuffle instructions. It cannot predict the speed of overlapping instruction pipelines, residency, cache traffic or execution under a power cap.

Inputs use deterministic seven-bit synthetic data from differences between two basis columns shifted by 64. They are packed on the host. The workload omits generation on device, final selection, proofs, network and pool work. It cannot be compared directly to the pipeline in [R39](../r39). A direct-equivalent MAC rate must be reported separately from physical arithmetic. Neither quantity is a hash rate.

## Calculation and exactness

The tile uses two 256-thread blocks. Each pair of warps owns 80 by 64 outputs. A warp works on 32 by 80 transposed outputs split into four 16 by 40 quadrants. Each step splits K into two groups of 64. A product uses five 16 by 8 by 32 MMA instructions on each of two consecutive K slices. Recombination takes place every step, before the history update. Adjacent lane groups exchange one parity by XOR-shuffle with offset four. Each half of the logical tile is held by a separate physical warp. Their histories are combined through shared memory at the end.

The direct path updates four sums with eight block products. The running path retains seven products. The temporary path folds seven short products into four sums after each slice. The formulas use Strassen's original seven products. The short path needs three unsigned products and four mixed-signed products. On inputs from 1 to 127, packed sums fit in unsigned bytes. For subtraction, adding a per-byte bias of 128, subtracting, then toggling the top bit gives the signed difference with no carry or borrow between bytes.

All direct final values are at most 1,057,030,144. The largest bound on a persistent product is 32,768 times 254 squared, or 2,114,060,288, below the signed 32-bit limit. Recombination is unsigned modulo 2^32. The CPU multiplies each short submatrix in FP32. The absolute sums in the short dot products stay below 2^24. Accumulation across steps uses integer words.

- [CPU proof](proof84.py) checks 64 coefficient identities, 64,516 packed pair positions, every output owner and 17 literal prefixes.
- [Independent lane simulation](proof84.cjs) verifies all 17 matrix and history buffers. The witness uses 77,987,840 physical byte products versus 89,128,960 direct products.
- [CPU workload](data84.py) tests one step, 17 steps and seven full jobs. All 25,081,446,400 cumulative matrix words and 156,759,040 history updates agreed. The manifest binds 2,434,375,680 packed input bytes and 68,935,680 final words.
- [Bridge checks](bridge84.py) repeat the literal case across 170 tiles at one, two and 17 steps. A separate 512-step test contains both extremes and computes an integer reference from four repeated increments. Both bounds were attained and all 4,096 history words of the reference tile were nonzero.

The algorithms use the Strassen formulation described in *Implementing Strassen's Algorithm with CUTLASS on NVIDIA Volta GPUs* (arXiv 1808.07984) and the integer m16n8k32 fragment layout in the NVIDIA PTX ISA. Results above were computed from this implementation.

## Static screen

The design enumerates all start positions and strides coprime to 7 or 8, two inner unroll settings and two assembler optimization levels. The running path uses a launch bound of one block. The other two variants also try a two-block bound. There are 380 distinct translation units and 752 different compiled images across 760 builds. Of the 760, 564 have no detected local-memory instructions, stack frame or compiler-reported spilling. All have the same 40 wide 64-bit and eight 128-bit input loads per expanded body.

| Frozen order | Zero-based build | Block bound | Registers | Expanded positions | Function positions |
|---|---:|---:|---:|---:|---:|
| Direct | 7 | 2 | 128 | 195 | 504 |
| Direct | 5 | 1 | 208 | 191 | 496 |
| Running | 271 | 1 | 239 | 500 | 832 |
| Temporary | 452 | 1 | 180 | 619 | 944 |

Each group excludes spill or stack use, mismatched load counts, and register counts outside its chosen range (at most 128 for the two-block bound, over 128 for the single-block bound). All 168 temporary two-block trials used local memory. Within each retained group minimize expanded loop positions, then total function positions, register count and catalog index. The four images are distinct. Actual occupancy and speed require device checks.

## Reproduce

Use this directory alongside the sealed [R60](../r60) sources. The first four checks use Python's standard library and Node. Recompilation needs Windows x64 and the local toolkit files checked in R60. CPU input generation uses NumPy. Keep the directory structure and original file bytes.

```powershell
python -I -B -S proof84.py --verify
node proof84.cjs
python -I -B -S choose84.py --verify
node survey84.cjs
python -I -B bridge84.py --quick
python -I -B bridge84.py --limits
python -I -B data84.py --create $scratch
python -I -B data84.py --check $scratch
python -I -B -S choose84.py --rebuild $toolkit
python -I -B -S choose84.py --full $toolkit
```

The scratch directory stores synthetic expected buffers and small case descriptions. Use a new directory to recompute every input and every prefix. The check command regenerates inputs against that cache. Compilation emits only comparison results. The four-image and complete rebuilds compare original source, PTX, image fingerprints, resource reports and instruction summaries. No GPU driver session is required.
