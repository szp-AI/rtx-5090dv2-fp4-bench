# 离线复现

本目录是对 [R37 固定提交](https://github.com/szp-AI/rtx-5090dv2-fp4-bench/commit/2fcc3d9d6d1d10a6fff68d1415c2e3b10714bc04) 的独立增补。原有提交的脚本和证据保持原样。所有复现命令从仓库根目录运行。请保留文件字节和换行符。

## 无显卡核对

```powershell
python -I -B r38/replay.py
python -I -B r38/test_replay.py
python -I -B r38/replay.py --json
```

建议 Python 3.12。独立复算只依赖标准库。成功表示记录、字节摘要和计算关系通过校验。原始 GPU 显存内容已在现场逐项比较，读者可看到核对结果、生成源码、参考摘要和计时记录。现场全部中间显存内容未归档。

| 文件 | 可复算内容 |
|---|---|
| [replay.py](replay.py) | 入口、确切分数比较、计时边界、功耗及份额核算 |
| [g1](g1) | 两轮配对试验、网格变体、硬件计数、首轮显存不足记录 |
| [DV2-P0](DV2-P0) | 原始双缓冲与双面板筛选、交叉顺序、全字核验和两次中断 |
| [DV2-Frontier](DV2-Frontier) | 固定线程束总量，改变线程块数量的分组实验和留出复验 |
| [DV2-Next](DV2-Next) 与 [DV2-Run](DV2-Run) | 两套配对试验使用的 CUDA 源码、离线编译器包装和设备读取辅助代码 |
| [prl](prl) | 匿名小时汇总、滚动窗口极值和本地日志计算脚本 |

## 从固定源码重新生成 CPU 参考

下列命令已在 Windows x64、Python 3.12 和 NumPy 环境核验。请使用当前分支完整检出。准备程序把父版本的模块与本次增补复制到仓库之外的新目录。它只在新目录中覆盖两个文件，用于统一记录和复算侧的 1,104 槽上限。原有 1,200 槽测试保留在父版本。增补版本运行 `k780_capacity38.py`。

```powershell
$lab = Join-Path ([System.IO.Path]::GetTempPath()) ('dv2-r38-' + [guid]::NewGuid().ToString('N'))
python -I -B r38/prepare_lab.py $lab
Push-Location $lab
python -B k780_capacity38.py
python -B decide_g1.py raw --full
python -B audit_or4.py
python -I -B wave_audit.py --full
Pop-Location
```

前两项配对实验的完整模式重建每个随机输入、FP32 结果和每发绑定，核对预热、正式输出与能耗窗。波次实验重新生成 CUDA 源码、每次输入和逐元素期望值。CUPTI 计数已经保存在记录里。以上步骤不要求启动 GPU 内核。

## 可选的本地编译验证

CUDA 二进制和厂商 DLL 不随本目录发布。使用本地已安装、与 [编译清单](DV2-Next/build2.json) 哈希一致的 NVRTC 13.2 及其工具。下面的 `$tools` 指向包含相应 DLL、cuobjdump.exe 和 nvdisasm.exe 的本地工具目录。可先复制检出目录再执行 `--save`，只把编译后摘要完全一致的镜像放入副本。

```powershell
python -I -B r38/DV2-P0/rebuild_pair.py $tools --save
python -I -B r38/DV2-P0/pair_cases.py
python -I -B r38/DV2-P0/guarded_confirm.py
python -I -B r38/DV2-Frontier/partition_trial.py --rebuild $tools --save
python -I -B r38/DV2-Frontier/partition_trial.py
python -I -B r38/DV2-Frontier/steady_partition.py $tools
```

第二条命令输出重新生成的参考数据。与 [pair_refs.json](DV2-P0/pair_refs.json) 按 JSON 对象比较。编译器、设备和操作系统版本变化可能改变镜像，哈希不一致时程序停止。此处没有下载工具、启动矿工或改变设备设置的步骤。

## 记录口径与复核边界

- 逻辑吞吐等于已完成且核对通过的逻辑操作数除以时长。时长为纳秒时，再除以 1,000 得到 TOPS。先汇总工作量和时长，再相除。反转顺序的两个窗口未合并为一个连续窗口。设备事件只作诊断。
- G1 的 `blocks` 每行依次是主机开始、结束和设备事件时长，均以纳秒表示。`warm_batches` 从性能计数中剔除，但输出仍须核对。独立分组连续试验的 `batches` 每行依次是开始偏移、结束偏移、设备事件时长、遥测和分组统计。分组统计依次为合格启动数、SM 改变、块内不一致、分配不匀和无共同时间。原因允许重叠。
- `partition01.json.gz` 中保留的统计由 `cohort.py` 对每个采样区间计算。详细矩阵已在本地复算。公开数据支持每次启动的计时与汇总复核。详细时序重算需要原始矩阵。分组实验的 `--full` 仅适用于具有原矩阵的实验副本。
- PRL 的 `rolling.json` 中 `reported_THS` 将屏幕读数用于其前一个区间，`forward_THS` 用于后一个区间，后者只作边界敏感性检查。每个时间窗采用左开右闭的整秒边界。公开材料未包含逐秒事件或账户资料。若自行复算自己的同格式单段日志，请将输出保存到本地非公开目录。
- 各次 GPU 试验均使用同一设备，保持原功率上限和自动频率。WDDM 监控用 NVML 的计算客户端减去图形客户端，并在配对及分组试验中额外检查引擎负载。历史矿工报告并不提供逐秒功耗上限证明。
- 分组实验的可比长停顿以一个线程束为锚，统计选定邻居在同一时间内完整包含的正常段。锚点存在重复及相关性，不能当成独立样本。看不到同 SM 邻居继续工作，并不能单凭这一点区分调度、功耗控制或其他硬件机制。
- 仍然缺少独立矿池结算、满足门槛的 24 小时生产实测、30 分钟合格 FP4 轨迹及独立板卡功耗计量。任何短测信号都不自动获得这些资格。
