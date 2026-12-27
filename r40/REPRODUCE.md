# 主机回放复现

## 标准库复算

从本分支仓库根目录运行。这里使用 64 位 Python 3.12。下列命令不依赖 NumPy、CUDA 或编译器。

```powershell
python -I -B r40/public_check.py
python -I -B r40/test_host.py
python -I -B r40/diagnostics.py r38
```

第一条命令校验文件清单、6 个短窗口的原始时间与摘要记录，以及长回放的 1,345 个连续分段汇总。每段有 64 次，记录首尾时间、相对处理延迟和固定节拍下的延迟。分段相互独立存储，来源是单个连续的主机任务。第二条命令包含正常复算和拒绝错误记录的回归用例。它们只检查公开证据的一致性，无法代替现场复测或独立见证。

如果本机另有同次回放的 `complete.npz` 和 `expected.bin`，把包含它们的目录作为额外参数传给 `public_check.py`，即可使用标准库重新核对所有 86,080 次收据和时序，要求还原的汇总与公开结果一致。

第三条命令使用 R38 的设备记录，计算分组重采样、计时差异及与能耗测量区间重合的完整批次。以下两条命令还需要本地长回放明细，变量 `$raw` 指向存放原始合成回放记录的目录。

```powershell
python -I -B r40/public_check.py $raw
python -I -B r40/timing.py $raw
```

## 数值验证

使用支持本次指令的 AMD Zen 4 或 Zen 5 主机，Windows x64、CPython 3.12、NumPy 2.5.5。示例采用 [Zig 0.14.1 官方发行版](https://ziglang.org/download/index.json) 的 Clang。编译器仅用来生成 CPU 代码。本目录不含可执行文件。只在支持目标 CPU 特性的环境执行自行编译的结果。

```powershell
$test = Join-Path ([IO.Path]::GetTempPath()) ('dv2-cpu-' + [guid]::NewGuid().ToString('N'))
$vectors = (Resolve-Path r36/s2).Path
Copy-Item -LiteralPath r40 -Destination $test -Recurse
Push-Location $test
zig cc -std=c17 -march=znver4 -O3 -g0 -fno-fast-math -Wall -Wextra -Werror -shared -o host.dll host.c
python -I -B engine.py
python -I -B validate.py $vectors
Pop-Location
```

[validate.py](validate.py) 使用本仓库 R36 的原始编码器、解码器及独立 K64 物理映射检查。重建的 8 个输入和输出摘要应与 [vectors.json](vectors.json) 一致。四套结构化输入与四套随机输入共检查 33,423,360 个输出字。随机组保留每 64 行一组互补掩码的限制，但符号和绝对值不再满足结构化变换关系。直接点积结果与显式 FP64 矩阵乘法匹配，包含 527,520 个零值。

## 重新生成预期摘要

在已完成上一步的工作副本内执行。此命令使用发布的合成计划，在本地分批重建数据。无需保存 TB 级原始数组。

```powershell
Push-Location $test
python -I -B preseal.py regenerated plan.json
Get-FileHash -Algorithm SHA256 regenerated/expected.bin
Pop-Location
```

将结果与 [lock.json](lock.json) 的 `manifest` 比较。重建同一计划不提供新实验的独立性。重建程序允许同版源码在本地编译得到不同的 DLL，正式启动新计时试验则要求运行镜像与新计划绑定的字节一致。

## 重新计时

以下命令使用新的随机合成计划。程序只在指定的新目录中写入记录。先运行短测，然后生成预期文件，最后运行一个约半小时的 CPU 回放。CPU 会读取数 TB 的内存数据。进程在 Windows 以较低优先级运行，计时结果受并发负载、处理器、系统调度与内存子系统影响。不要用这些命令评估 GPU 或真实总线的传输能力。

```powershell
Push-Location $test
python -I -B pipeline.py pilot pilot-new
python -I -B preseal.py run-new
python -I -B pipeline.py full run-new
python -I -B audit_host.py run-new/complete.npz run-new/expected.bin run-new/full.json.gz
Pop-Location
```

每次分配独立的当前槽，四槽循环。在前一次占用的每个读者都返回、逐字检查完成且有序提交后才可重写。完整试验检查启动顺序、读者顺序、复用边界、每发摘要、两侧原始整批摘要、批索引、总时长及保存后的逐项回读。以全部工作结束后检查通过为条件。记录没有把模拟延迟计为实测 PCIe 数据。
