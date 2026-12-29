# 用同一份稀疏 FP4 机器码比较两种驻留容量

新试验优先使用[完整轮换与收件顺序检查](order.md)。原 646 发计划保留用于重放。新计划显式添加 `--balanced`，共 1,286 发，仍执行原来的时间上限。以下原计划的计数只适用于不加该选项的情形。

## 同镜像驱动查询与未完成的设备记录

同一张卡按原 400 W 设置运行，预检核对 10 个机器码镜像和 37,601,280 个 CPU 参考字。两次在空闲检查阶段退出，未产生设备成绩。随后通过 12 次空闲检查，在同一个 c8x64 函数上以 0、14,336、29,696 字节查询 `cuOccupancyMaxActiveBlocksPerMultiprocessor`。驱动返回值与下表一致。每块 8 个线程束，对应的理论容量为 48、48、24 束。实际活跃线程束需要单独的硬件计数，不能从这三个数直接得出。

均衡计划留下 898 条完整记录，共 3,751,772,160 个输出字，已记录行逐字检查与保护区均通过。随后 Windows GPU 引擎计数器读取返回 `0xc0000bba`、零行，程序按原安全检查中止。收尾和释放后的检查完成，整轮仍为 `complete=false`。零行不等于零占用，不能给缺失的监控补值。未拼接其他记录或从中断数据计算吞吐。

[Node 只读复核](capacity_only.cjs) 从组序号和奇偶校验重建 1,286 发完整计划，调用既有排程检查器并核对摘要、镜像、三档容量和已记录前缀。另对 12 种篡改执行拒绝测试。仅在本地对上述中断类型使用 `node capacity_only.cjs PRIVATE_SCREEN.json.gz`。正常完成的试验仍需原 Python 复核。该工具不会把未完成的记录提升为合格结果。

## 实验设计

这个实验检查 R61 四个累加片段的布局是否受益于更高的线程束驻留容量。R61 改变了每束输出、寄存器和网格规模，这里只切换启动时申请的动态共享内存，使用同一个已加载的函数。

固定 R61 的 c8x64，1020 个线程块，每块 256 线程，每线程 40 个寄存器。每次正式启动共 510 个 128 × 64 面板，每个输出执行 65,536 次逻辑 K128 累加。每个乘加计两次，合计 70,093,866,270,720 次等效运算。三组都使用同一指令流、同一有序稀疏 FP4 物理输入和 FP32 参考，内核不读写额外申请的空间。

| 申请量／块 | 驱动查询必须返回的块数／SM | 对应线程束容量／SM | 满容量下按每块额外保留 1 KiB 估算 |
|---|---:|---:|---:|
| 0 KiB | 6 | 48 | 6 KiB |
| 14 KiB | 6 | 48 | 90 KiB |
| 29 KiB | 3 | 24 | 90 KiB |

主对照比较 14 和 29 KiB。二者在简化模型中每 SM 合计保留量相同，网格均可按整数波次分配。另比较 14 和 0 KiB，检查在相同容量时申请空间本身的影响。驱动返回值只表示理论并发容量。实际同时执行量、缓存划分、调度、频率、波次尾部和启动费用仍可影响结果。某一配置的速度差不能单独证明硬件限制的来源。

容量假设参考 NVIDIA 的 [Blackwell 调优指南](https://docs.nvidia.com/cuda/blackwell-tuning-guide/) 和 [驱动占用率接口](https://docs.nvidia.com/cuda/cuda-driver-api/group__CUDA__OCCUPANCY.html)。不设置共享内存划分偏好，不提高每块的动态内存上限。按字节将同一个数值传给占用率查询和 [cuLaunchKernel](https://docs.nvidia.com/cuda/cuda-driver-api/group__CUDA__EXEC.html)。实机容量不符时直接中止。

[保持最少波数相同的补充设计](ladder.md)在满容量合计 90 KiB 的简化模型下找到三个两波档位，并给出整 KiB 取整后容量不变的反例。只作离线复核，原设备入口仍使用上表三档。

## 计量

每组先各做一次布局和一次预热。两对比较各自使用 R61 的 3、4 号输入，这些输入已经公开。每个输入、方向、比较组合都执行 00010111 正序或反序的八种循环移位。每组十次启动，先执行环末两项建立前序，再计八次成绩。每个位置与前两项组合中两臂各有一次。更长的状态依赖和随时间变化的干扰仍可能存在。

计分 512 次，建立前序 128 次，加布局和预热共 646 次。每次读回并比对 4,177,920 个原始 FP32 字和两端保护区，总计 2,698,936,320 字。保留 R61 的输入回读、空闲检查、运行中监控和事后复核。运行和重放都要求每批进场时间 `include_start` 距监控起点严格小于 100 秒，已进入的批次可以稍后完成。每批仅一发。记录墙钟和 CUDA 事件，两种时长均不含回读。逐次检查会改变下一次启动的初始状态。连续吞吐必须另行验证。

两个输入和两个方向分别列出每臂 32 次的总运算量除以总时长。主比值大于 1 表示 14 KiB 较快。先查看两方向、两时钟和两输入是否一致，再与 14 对 0 KiB 的偏差比较。结果仅用于选择后续持续实验，没有正式达标标记。

### 如何判断一份记录能否比较

原始记录和复核摘要保存在同一压缩文件中。缺行、错序、错误输出或保护区异常仍会中止。完整记录的状态为 `SCREEN_ONLY` 或 `INCONCLUSIVE`，两者的 `qualification` 均为假。后者保留原始行、两臂时长总和、异常原因和位置，所有组都省略 TOPS 和提速比，禁止据此提名。行号从零开始。重放时重新计算摘要，核对已保存的内容。

- 计量区间两端的累计能量必须增长，区间内部须有非零功率读数。这样可以识别全零传感器轨迹，无法证明功率准确或逐发归属。
- 每次拦截保留 CUDA 驱动返回的单精度毫秒值，独立按毫秒乘一百万再取整核对事件纳秒值。从调用内核到流同步返回的主机计时必须为正且落在原墙钟时长以内。两段主机计时使用同一个时钟源。
- 除布局探针外，任一完整启动短于 1 ms 就暂停评价，优先核查微秒、毫秒与纳秒换算。该提醒针对约数十毫秒量级的既有短测，不能用来断言设备速度上限。若 CUDA 事件超过墙钟的 105% 再加 0.1 ms，或墙钟超过事件两倍，同样暂停评价。主机调度延迟也可能触发此项。
- 对相同输入、方向和配置对，若两种计时的速率比指向相反的胜者，且较大比值比较小比值高至少 1%，暂停评价。无论方向如何，相差至少 10% 也暂停评价。这些是排查量纲和时钟差异的保守筛查规则，没有统计显著性含义，不能替代持续验收。更小的差异仍需人工复查。
- 起始事件与提交内核之间的延迟可能同时影响两种计时。复核时还将两者分别与同组的 `inner_ns` 合计比值按以上门限比较。这个区间从调用内核前到流同步返回，只用于检查一致性，不能单独测出内核执行时间。模拟中，14 和 29 KiB 的外层用时分别为 31 和 39 ms，内层均为 30 ms，表面上快 25.8% 的结果会被标为无法评价。若内层对应为 30 和 38 ms，则保留短测结果。

**原有程序不会自动继承动态共享内存参数。** validation-20261228 版 `stream_device.py` 和 `warp_trial.py` 在启动时写入 0 字节，原始 R61 的 Work.run 也使用 0。单独转交内核名 c8x64 会丢失 14 或 29 KiB 的条件。转入连续测量时用下文的专用入口。

## 复现

ROOT 是包含 r38、r60、r61 的目录，来自 bench-dv2-400w-20261227 的 b2d95cab309d3879f357d13b56013a007bde9560，保留 LF。REF 是相同版本的 r36/s2。NVRTC 是 R38 校验过的 Windows x64 工具目录。前两条可使用 Python 3.12 标准库，第三、四条需要 NumPy 2.x。下列命令均不启动 GPU。

```sh
python -I -B residency.py ROOT
python -I -B test_residency.py
python -I -B test_residency.py ROOT
python -I -B residency.py ROOT --reference REF --compiler NVRTC
```

本机离线复核通过。两种 CPU 算法对九组输入比较了 37,601,280 字，十个镜像全部匹配。模拟运行覆盖全部 646 次，加入依赖位置、方向、输入及前两项的延迟后，16 组比值均为 1。原有 14 个错误用例全部拒收，另有 10 组能量、单位或双时钟异常全部保留为无法评价，未输出提速比或吞吐。带 ROOT 的模拟测试还会调用原始 Work.run 核对参数位置和主机读回逻辑，使用 R61 复核器在内存中重放含 1,307 个检查点的合成记录，并确认 30 批超时进场的记录被拒收。此段为原计划的离线结果。

设备命令仅供单卡独占空闲时执行。沿用 R61 的驱动 595.79、400 W 设置及温度保护。外部工作正在运行时退出。不会停矿或修改设置。NEW_DIR 必须不存在。复核命令只读取封存记录，无法独立证明来源。

```sh
python -I -B residency.py ROOT --reference REF --compiler NVRTC --device NEW_DIR
python -I -B residency.py ROOT --review NEW_DIR/residency.json.gz
```

## 将驻留条件带入连续程序

[resident_stream.py](resident_stream.py) 复用原有六槽传输和一条计算流。每次用同一函数查询所有三档容量，查询结果必须与表格一致。对布局检查、正式启动和结束检查使用所选的同一申请量。每次调用核对函数、网格、线程、流、参数表和循环次数，再替换启动接口中的共享内存字节数。程序分别记录总启动数和布局次数，完成时应为计分次数加十和两次。异常时恢复调用路径，保留未完成状态。

**申请量也必须进入批次回执。** 0 与 14 KiB 的预期容量都是 6 块，镜像、输入和输出也相同。只记录这些字段无法区分它们。现在每批 16 发的摘要还绑定每块申请字节数和每 SM 预期块数。主机演练的三组各 32 发，逐发数据和预封批次摘要完全相同，六个运行时批次摘要各不相同。将 0 KiB 的配置及两份清单的运行时信息一起换成 14 KiB，保留原回执和正确的外层文件摘要，Python 和 Node 均在批次检查拒绝。

模拟驱动把三种申请量各两次布局、两次完整循环的调用序列与原入口逐项比对，唯一变化是申请字节数。错误容量、启动几何变化和重复绑定均触发拒绝。离线预检另核对了十个镜像、九组控制样本和两份清单。**以上结果只验证主机程序。** 由程序记录的参数不能独立证明设备实际驻留数或执行速度。

### 离线复现

在本目录执行。BUILD 为经过校验的 R40 主机目录。LOCK1 和 LOCK2 按 [stream_plan.json](../validation-20261228/stream_plan.json) 预封顺序提供，各含 plan.json、lock.json 和 expected.bin。三个输出目录均须为新路径。复算使用 Python 3.12、NumPy 2.x、Node 24。需要本地封存清单及匹配版本的主机库。

```text
python -I -B test_adapter.py
python -I -B test_handoff.py
python -I -B resident_stream.py ROOT BUILD LOCK1 LOCK2 --kib 29 --reference REF --compiler NVRTC
python -I -B resident_stream.py ROOT BUILD LOCK1 LOCK2 --mode host --count 32 --kib 0 --target H0
python -I -B resident_stream.py ROOT BUILD LOCK1 LOCK2 --mode host --count 32 --kib 14 --target H14
python -I -B resident_stream.py ROOT BUILD LOCK1 LOCK2 --mode host --count 32 --kib 29 --target H29
python -I -B test_handoff.py --host H0 H14 H29 --locks LOCK1 LOCK2
```

### 设备阶段

仅在生产与其他采集结束、同卡独占空闲、原安全条件均满足时执行。先复核短测的输入与位置轮换，选定一档，K 取 0、14 或 29，SCREEN 是本机的 residency.json.gz。程序拒绝模拟、未完成和无法评价的短测。不会自动选取最快档。驱动报告的容量不合、争用、超温或错算都应中止当次试验。先运行有限试测并复核，再决定是否开启连续窗口。两个阶段都要通过[计分期间的电表复核](../six/progress.md)。PILOT 和 LONG 各自使用新目录。

```text
python -I -B resident_stream.py ROOT BUILD LOCK1 LOCK2 --mode pilot --kib K --screen SCREEN --reference REF --compiler NVRTC --target PILOT
python -I -B resident_stream.py ROOT BUILD LOCK1 LOCK2 --review PILOT --screen SCREEN
python -I -B resident_stream.py ROOT BUILD LOCK1 LOCK2 --mode duration --kib K --screen SCREEN --pilot PILOT --reference REF --compiler NVRTC --target LONG
python -I -B resident_stream.py ROOT BUILD LOCK1 LOCK2 --review LONG --screen SCREEN --pilot PILOT
```

完整试验和复核都要求同一短测、同一镜像及申请量、同一试测回执。主机与试测的 device_pass 均为空。连续窗口按[原计量范围](../six/continuous.md)从编码前至排空、校验、线程退出及末次窗口监控结束，至少 1,800 秒。正确等效运算总数除以完整墙钟，前后十项控制检查不计工作量。通用复算器单独运行时保留空值，专用入口重放完整三阶段记录后才评估目标。
