# RTX 5090 D v2 的 FP4 短时吞吐测试

[R35 空白起点与 q16 快判](K780-R35.md) · [分组轨迹图](r35/gaps.svg) · [主批](r35/raw) · [精细标量对照](r35/fine) · [q16 与边界回读](r35/gate) · [摘要](r35/summary.json) · [CPU 复算](k780_audit35.py)。400 W 上限下，纯 INT32 与 FP32 也出现覆盖 170 个 SM 的长空白。192 次有标记的启动中，首次空白 42/59 接近 412 µs 整数倍，后续 0/20。修正 K64 输入打包后 q16 为 936.83 等效 TOPS，q0 为 2288.33。203 个末端校正用例通过。未执行 q5，未改矿工，两个长时目标未验收。

[R34 短时恢复、FP4 编码与能耗计数](K780-R34.md) · [实测曲线](r34/curves.svg) · [主批原始数据](r34/raw) · [独立补采](r34/extra) · [摘要](r34/summary.json) · [复算](k780_audit34.py)。400 W 上限，1066 个正式窗口。五种 FP4 编码的 10 秒级窗口按臂合并最高 2266.04 等效 TOPS。计入恢复间隔后，384 窗均未越过 0.415。低寄存器 30% 混跑在 16 波仍落后纯 Tensor 5.58%。空载累计能耗斜率随查询频率显著变化。两项长时目标仍未验收。

[R33 分流、能耗阶跃与短时越线](K780-R33.md) · [主测原始 JSON](k780_measure33.json.gz) · [同工作量复验](k780_matched33.json.gz) · [汇总](r33_summary.json) · [CPU 复算](k780_audit33.py)。400 W 上限下，phase3 对 head12 在 16 个新种子上均胜出，提升 2.66%。对照六个分流比例，四种波数下均为纯 Tensor 领先。原版稀疏 FP4 最快一次 3526.13 等效 TOPS，仅持续 0.6212 ms。四段 10 秒窗口合并为 2188.64 等效 TOPS，等工作量下重复短启动未保住峰值。两个长时目标均未验收。

[R32 整卡墙钟对照](K780-R32.md) · [原始 JSON](k780_measure32.json.gz) · [各镜像的 SHA-256 与结果](r32/summary.json) · [CPU 复算](k780_audit32.py)。400 W 上限下，12 个不同镜像共 96 个计时窗口，33,408 次计时启动。K780 矩阵基线 547.05 TOPS，双面板稀疏 FP4 基线 2157.31 等效 TOPS，均领先本组变体。混合 INT8 的 phase3 比 head12 快 2.50%。整卡墙钟折算的最高单窗 Tensor 指令率为 0.395317 instr/ns/SM。完整矿工未完成 A/B，两个长时目标仍未验收。

[R26 线程束分组与 K780 移植](K780-TRANSFER.md) · [CPU 复算](k780_audit26.py) · [上游可选补丁](k780_port26.patch)。在每 SM 有 4 个矩阵线程束、每束 8 条独立累加链的合成任务上，分散分组使完整 CUDA 事件吞吐提高 7.33%（INT8）和 8.55%（稀疏 FP4）。K780 双页索引预取在 8 组新输入中只赢 4 组，合并增益 0.19%，区间跨零。完整矿工未替换，持续 400 TH/s 和 3352 TOPS 均未验收。

[R25 实卡对照与异步双缓冲](K780-ISSUE.md) · [离线复算](k780_audit25.py) · [八份数据校验值](K780-R25-SHA256.txt)。分块矩阵任务四组独立输入从 344.91 提高到 506.96 TOPS，提升 46.98%。K780 原版矩阵阶段仍有 558.00 TOPS，提前规约未获持续增益。固定输入稀疏 FP4 实耗 60.030 秒为 2235.65 等效 TOPS。完整矿工未替换，两个长时目标均未验收。

[校正伙伴对与群窗的交集判据](K780-WINDOWS.md) · [离线复算](k780_window_geometry.py)。新增 1,344 次默认频率复验。短间隔中前置 CUDA 事件落入 1.65–1.80 ms 的 179 次均出现组间落后，窗口外还有 369 次。等 512 µs 虽消除这批落后，整体吞吐下降 8.87%。

[固定工作量、恢复间隔和连续提交](K780-RECOVERY.md) · [离线复算](k780_recovery_audit.py)。默认频率下，等待 512 µs 后组间落后从 82/256 次降至 0/256 次，整段平均多花 407 µs。把等量标量任务移到两轮矩阵之间，独立复验单轮吞吐提高 7.42%，连续 12 轮仅提高 0.45%，第 2 至第 12 次起点间的吞吐变化为 −0.13%。未证实持续提速。

[前置实测时长与后续进度](K780-PREFIX.md) · [离线复算](k780_prefix_audit.py)。只看 8 段的 960 次矩阵前置记录，前置 CUDA 事件落入 1.65 至 1.80 ms 时有 326/408 次明显组间落后，窗口外为 48/552 次。这是探索性分层，尚需固定工作量和随机间隔复测。没有新的持续吞吐成绩。

[K780 索引修正、线程束进度和调度对照](K780-PROGRESS.md) · [离线复算](k780_progress_audit.py) · [全量 CPU 对照](k780_index_cpu.py)。旧 840 次短尺寸诊断中有 560 次的预取索引偏离自然顺序，完整尺寸不受影响。修正后重新采集 3360 次。两组分别先做矩阵与标量任务时，矩阵组最晚通过后续第 4 段的时间落后超过 100 µs 的有 1155/2880 次，反向 0 次。移动同步、改变预取和动态分工均未稳定提速。两个持续目标仍未达成。

[写回延迟、不同输入的功耗与 24 小时挖矿窗口](K780-POWER.md) · [CPU 复算](k780_power_audit.py)。4800 次新启动中，16 次大延迟只占完整事件总时长的 0.134%。10 次有写回后标记，其中 9 次主要慢在该标记之后，1 次慢在两标记之间。FP4 换输入后功耗读数增加约 120 W，吞吐变化约 −0.34%。两种写回改动未带来稳定提速，两个持续目标仍未达成。

[880 次新启动与准备内核复测](K780-TAIL.md) · [逐次预测](k780_predictions.csv) · [实验补丁](k780_fuse.patch)。独立 400 次启动中，预警漏掉 8 次矩阵侧异常，全部 170 个 SM 最慢的一段均在末段。合并准备步骤后，逐份处理的组合吞吐提高 0.16%，区间跨零。60 秒稀疏 FP4 为 2223.48 等效 TOPS，未验证持续 400 TH/s 或 3352 TOPS。

[跨启动负载实验与 2788 次 K780 计时](K780-HISTORY.md) · [逐 SM 对照图](k780_history.svg) · [标准版 5090 对照协议](K780-PEER.md)。在同一次 K780 启动中，先做约 1.6 ms INT8 的组有 391/1700 次观测超过 200 µs，同期标量组为 0/1700。长段耗时能解释大部分约 42% 的速率下降。尚无标准版同条件计数或稳定提速方案。

[72 次 PM 分时采集与时间图](K780-PM.md) · [相对时间和计数](k780_pm.json.gz) · [CPU 复算](k780_pm_audit.py)。纯 INT8 早、后段的每活跃周期 Tensor 指令数下降 42.25%，未插桩 K780 下降 36.83%。FP32 累加对照下降 0.36%。尚未定位到具体限速机制，未达到持续 400 TH/s 或 3352 稀疏等效 TOPS。

[CUPTI 硬件计数与 576 次排列实测](K780-COUNTERS.md) · [原始计数](k780_range_named.json) · [CPU 复算](k780_range_audit.py)。132 个区间均按名称匹配。K780 与纯 INT8 的每条 Tensor 指令分别对应 6.30、6.32 个 SM 活跃周期。新的列排列降低了冲突模型得分，未改善实际吞吐。

[K780 与 INT8、稀疏 FP4 的慢段实测](K780-CADENCE.md) · [两轮对照图](k780_bridge.png) · [CPU 全量复算](k780_cadence_audit.py)。活跃块数降到 34、功耗读数约 171 W 时，每个活跃 SM 的持续吞吐变化不到 1%。同一进程内，多种矩阵指令出现类似的分组慢段。尚未确定实现层级，未达到持续 400 TH/s 或 3352 等效 TOPS。

[独占复测与慢段间隔](K780-IDLE.md) · [共享对照](K780-FIXED.md) · [CPU 复算](k780_windows_audit.py)　矿工暂停后，119 次稀疏 FP4 整次启动中有 54 次达到 3352 等效 TOPS，最长 0.430848 ms。相同总工作量连续分批未能维持。新分块的首筛优势没有在独立输入上重现。

[5090 D v2 实卡对照](K780-DEVICE.md) · [分块内核](k780_split.cuh) · [原始计时](k780_device.json) · [CPU 复算](k780_audit.py)　71 个配置、五组复测及 400 W 持续计时。原版仍是基线，未证实持续解锁。

[K780 主循环调度与寄存器压力](K780-PIPELINE.md) · [候选补丁](k780_pipeline.patch) · [编译对照数据](k780_sass.json)　首轮静态分析，含后续编译复现记录。

[Pearl INT8 离线内核实验](PRL-INT8.md) · [可复核数据](k780_offline.json)　已完成 CPU 校验与 SM 12.0 离线编译。候选内核尚未上卡，实际矿速增益未知。

**Preliminary benchmark • no firmware or driver changes • no sustained unlock demonstrated**

Of 202 timed launches under a concurrent GPU workload, 19 register-reuse samples averaged at least 3,352 sparse-equivalent TOPS over their individual CUDA event intervals. The longest such interval was 0.395328 ms. None of the 60 separate GEMM samples reached this rate. No idle GPU or matched RTX 5090 control was available. Test data, source and an offline report are included. Run `python -B audit.py` to recompute the throughput figures without a GPU.

这里测量的运算为 D = A × B + C。A 和 B 使用 FP4 E2M1，C 和 D 使用 FP32。稀疏等效吞吐量包含按稠密矩阵尺寸折算的工作量，不能用作纯 FP32 浮点算力或模型推理速度。标准版 RTX 5090 的非 Tensor FP32 规格为 104.8 TFLOPS。

本地实验记录 · 2026-12-24 · 单卡 · 400 W 功耗上限 · 与 PRL 矿工并行

**结论**　这张卡可以在极短的稀疏 FP4 矩阵运算中测到超过 3352 的等效 TOPS。最长达标样本为 0.395328 ms。没有改动显卡配置，未验证持续 3352 TOPS、标准版 5090 的同负载表现或永久解锁。报告中的微秒级时间均指一次完整内核的平均吞吐所对应的 CUDA 事件区间，无法证明该区间内每一瞬间均达到相同速率。

## 先看哪些数据

| 实验 | 正式样本 | 看点 |
| --- | ---: | --- |
| repeat | 30 | 同一稀疏 FP4 内核 4 次达到目标，峰值 3875.83，中位数 648.59，按总运算量除以总计时得到 780.03 |
| duration | 40 | 5 种循环长度各 8 次，64 和 128 轮各 1 次达标，256、512、1024 轮均无达标样本 |
| compare | 24 | 6 种组合各 4 次，包含稠密对照。最高 3917.76 来自 4 链 UE8M0 4X 稀疏测试，仅 0.186368 ms |
| resident | 40 | 带符号矩阵放入寄存器后重复乘加，8 次达标，最长 0.395328 ms，该次为 3693.87 |
| longer | 8 | 复用次数增至 4096 和 8192，各 4 次，均未达标，峰值 1288.19 |
| gemm | 60 | 矩阵乘法 6 个实现各 10 次，最高 586.37。32×32 分块、展开深度 1 的稠密与稀疏中位数分别为 66.41 和 123.78，约 1.86 倍 |

数字单位为等效 TOPS。测试程序不改驱动、固件、显卡频率、功耗上限、矿工配置或进程优先级。正式样本的 CUDA 事件合计约 201 ms，不含初始试跑、预热、正确性验证、拷贝和各轮间隔。所有结果均在同一块正在挖矿的显卡上采集。该卡在其他应用中的性能不会因运行本测试自动改变。

## 口径与正确性

NVIDIA 规格页标注 RTX 5090 D v2 为 2375 AI TOPS，RTX 5090 为 3352 AI TOPS。Blackwell 白皮书第 48 页显示标准版 FP4 输入、FP32 累加的稠密与稀疏峰值为 1676 与 3352，按 Boost 频率计算。这里的稀疏计算以稠密等价运算量计数，乘加为两次操作。压缩后实际参与乘加的元素数约为稠密的一半。稀疏计数只适用于符合结构限制的输入。

- **微基准**　直接执行 sm_120a 的 mma 和 mma.sp::ordered_metadata。每个 warp 的稠密形状为 16×8×64，稀疏为 16×8×128。矩阵 A 每 8 个元素按相邻两元素成对，四对中保留两对。计算式为 warp 数 × 循环轮数 × 32 × 2 × 16 × 8 × K。不同累加链轮流使用这 32 条指令，链数没有再乘入计数。各 FP32 累加器以不同初值开始。模式 0 为常数 1，模式 1、2 用不同元数据选择 B 的不同位置，模式 3 对 A 乘 0.5。各模式先跑小样本检查，再按计划计时。每次写回所有结果并逐值比对。
- **额外计时**　微基准还采集设备全局时钟，取所有线程块中最早的开始标记到最晚的结束标记，含块内同步。该计时与 CUDA 事件都在同一 GPU 上，仅用于核对区间。所有主结果都采用 CUDA 事件，不改用更短计时。
- **带符号复用测试**　以种子 34019 生成 E2M1 权重和输入。矩阵大小 M=2720、N=1024、K=128。把同一组寄存器操作数重复乘加，计入实际执行的每次乘加。参考输出等于 CPU 矩阵乘积乘复用次数。复用同一数据的次数不能当成独立推理样本数。
- **独立矩阵乘法**　种子 41237，M=2720、N=1024、K=4096，按 2MNK 计数。两个内核分别读取稠密表示和压缩表示。两者使用相同的权重与输入，缩放因子为 1。权重每 8 个值固定保留前 4 个，后 4 个已为零。脚本不会自动把普通模型无损转换成此结构。分块宽度和 K 方向展开深度见各行数据。每次计算的 2,785,280 个 FP32 输出都与 CPU 对照相等。计时包括 GPU 上的操作数读入与结果写出，不含主机打包、上传、下载及 CPU 校验。这里没有完整模型、量化误差评估或端到端推理，也未使用经过厂商调优的 GEMM 库。
- **统计**　TOPS = 等效操作数 ÷ CUDA 事件毫秒数 ÷ 10⁹。中位数取各次 TOPS 的中位数，合并吞吐以总操作数除以全部计时的总和。只汇总相同配置更有解释力。组内试次数有限，资料保留了全部正式样本。没有剔除慢样本。

## 本机环境与限制

Windows x64，Python 3.12.10，NumPy 2.5.5，NVIDIA 595.79，170 个 SM，CUDA 驱动接口 13.2。正式测试中的间隔采样显示图形时钟 2842–2872 MHz，核心温度 50–51 °C，功耗上限均为 400 W。这些采样不能代表每个内核执行时的瞬时频率、板卡功耗或显存结温。短内核、时钟变化、系统调度、其他计算负载和缓存均可能影响结果。没有同机标准版 5090 对照，无法将差异单独归因于硬件限制或调度。

运行时只读本机矿工状态，未导出矿池、账号、钱包、主机名、GPU 序列号或登录信息。持续满载测试可能挤占 PRL 算力，因此只进行了有间隔的短测试。若要进一步验证持续达标，需要独占 GPU 的长时间对照，记录各时间窗口的实际数值、功耗和时钟，并由另一台标准版 5090 在相同协议下复测。

## 离线检查与复现

用浏览器打开压缩包内的 HTML 即可查看图表，无网络依赖。只复核已有数据时，在解压目录运行以下命令即可，无需显卡或 NumPy。

```powershell
python -B audit.py
```

重新测试会短暂占用 GPU。仅适用于 Windows x64、单个计算能力 12.0 的 GPU、支持 PTX 9.1 的驱动、可用的 nvidia-smi 和 64 位 Python 3.10 以上版本。后面三个矩阵实验需要 NumPy。程序默认在 127.0.0.1 的 12001 端口只读本地 Pearl 矿工摘要。它会在矿工断连、无效份额增加、检测到重启，或采样发现上限不为 400 W、显存余量不足 2 GiB、核心温度达到 65 °C 时停止。以上阈值只用于本实验。没有本地矿工的独立对照机可手动指定 `--standalone`，功耗和温度检查仍启用。各条命令独立运行，拒绝覆盖输出。

```powershell
python -B probe.py repeat new-repeat.json
python -B probe.py duration new-duration.json
python -B probe.py compare new-compare.json
python -B gemm.py new-gemm.json
python -B resident.py new-resident.json
python -B resident.py new-longer.json --longer
python -B audit.py new-repeat.json new-duration.json new-compare.json new-gemm.json new-resident.json new-longer.json
```

## NVIDIA 公开资料

- [GeForce RTX 5090 D v2 产品规格](https://www.nvidia.cn/geforce/graphics-cards/50-series/rtx-5090-d-v2/)
- [GeForce RTX 5090 产品规格](https://www.nvidia.com/en-us/geforce/graphics-cards/50-series/rtx-5090/)
- [RTX Blackwell 架构白皮书，第 48 页](https://images.nvidia.cn/aem-dam/Solutions/geforce/blackwell/nvidia-rtx-blackwell-gpu-architecture.pdf#page=48)
- [PTX ISA 文档，矩阵乘加、稀疏元数据与全局计时器](https://docs.nvidia.com/cuda/parallel-thread-execution/)
