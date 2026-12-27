# 复算、重建和短测

## 无需 GPU 的复算

从仓库根目录运行。公开记录以每段功率计的第一次采样为能耗零点，保留单调时钟的相对偏移。程序不依赖时区、主机名称或序列号。

```powershell
python -I -B r41/audit_lt.py
python -I -B r41/test_lt.py
```

第一条命令用 Python 3.12 标准库核对清单、控制试验、算法与矩阵选择、所有计时组、监控、工作量及吞吐。第二条在记录的内存副本上引入错误，验证这些错误会被拒收。记录能检查内部一致性，无法单靠公开文件证明采集来源。

以下命令需要 NumPy 2.5.5。逐个重建已发布的 13 套输入，检查每份输入、缩放表、完整参考输出和所选输出布局的 SHA-256。留出集在计时前生成，只将胜出的尺寸用于最终复测。

```powershell
python -I -B r41/rebuild_inputs.py
```

## 重新运行的条件

本次使用 Windows x64、WDDM、单张 RTX 5090 D v2、170 SM、驱动 595.79、原有 400 W 上限及 64 位 CPython 3.12。主机需为输入和参考计算留足内存，建议运行前留出至少 8 GiB。设备分配要求仍有 5 GiB 以上余量。程序不包含矿工控制、联网、改功率或改频率的功能。

需要独立提供以下依赖。公开包不含厂商 DLL、头文件、可执行镜像或用户原始日志。

- 使用 [NVIDIA cuSPARSELt 0.10.0 发行清单](https://developer.download.nvidia.com/compute/cusparselt/redist/redistrib_0.10.0.json) 中 Windows x86_64 CUDA 13 版本。压缩包 SHA-256 为 `a98c0eac0972231d6e4d18b4b623676b8ee3227fcf1275c993431beb39ca7231`。库与 NVRTC 的 SHA-256 固定在 [lt_api.py](lt_api.py)。
- 使用与 [R38](../r38/REPRODUCE.md) 一致的 CUDA 13.2 NVRTC 工具目录和 [NVIDIA CUDA 13.2 运行时](https://developer.download.nvidia.com/compute/cuda/redist/redistrib_13.2.0.json)。运行时库和 cuSPARSELt 放在同一个专用目录。示例中 `$dll` 是 cusparseLt_13.dll 文件路径，`$tools` 是 NVRTC 工具目录路径。
- 在完整分支检出目录执行以下命令，目标目录必须是全新的外部目录。第一条命令及编译步骤均不会向设备派发计算。

```powershell
$lab = Join-Path ([IO.Path]::GetTempPath()) ('dv2-lt-' + [guid]::NewGuid().ToString('N'))
$nv = Join-Path $tools 'nvrtc64_130_0.dll'
python -I -B r38/prepare_lab.py (Join-Path $lab 'g1')
Copy-Item -LiteralPath r41 -Destination $lab -Recurse
foreach ($dir in @('DV2-P0','DV2-Next','DV2-Run')) {
    Copy-Item -LiteralPath (Join-Path 'r38' $dir) -Destination $lab -Recurse
}
Push-Location $lab
python -I -B DV2-P0/rebuild_pair.py $tools --save
python -I -B r41/lt_runner.py $dll $nv --small
Pop-Location
```

单独重跑 GPU 试验需要已有授权、独占空闲的合规显卡和全新输出文件。以下显式参数会加载设备，预先生成完整主机数据，最多等待 360 秒，再做 12 次空闲检查。首次使用与硬件不相容的环境可能直接停止。当前版本没有自动重试或自动长测。

```powershell
Push-Location $lab
python -I -B -u r41/lt_runner.py $dll $nv --device new-measurement.json.gz
Pop-Location
```

复算自测记录前，复制该记录并将每个窗口的累计能耗改成相对值。对于 `windows` 中每个对象的 `meter` 行数组，用第三个字段减去该对象第一行的原始第三字段。其他内容原样保留。运行 `audit_lt.py` 时把副本路径作为唯一参数，即可跳过发布清单检查并执行数据检查。相对时钟数字不需要变换。

## 计时及核对

每个 `batches` 行依次为主机开始、主机结束、CUDA 事件历时（均为 ns）和 4 次启动。四个独立输出区在同一个非默认流上先写入，再启动 [R38 全字比较器](../r38/DV2-P0/all_words.cu)。比较器对每个线程所分配的 128 位向量执行按位比较，完成后覆盖成禁止值，避免下一次遗漏写入却通过。结果按线程计数，在每批结束后与完整线程数比较，同时逐字节检查前后各 4,096 字节的保护区。

CUDA 事件包围四次矩阵乘法调用。墙钟还计入提交、设备比较、主机回读计数、保护区检查、同步和区间内的监控。矩阵构造、CPU 参考、传入、压缩、单独的首份全输出主机回读以及结束后的输入读回均在计时外。主机端和 CUDA 事件都是实测值，均不代表完整生产请求吞吐。

每个 `meter` 行包含 NVML 调用前后相对 ns、相对累计 mJ 和遥测字段。短测中的能耗采样量化明显，只在较长窗口上解释累计差值。没有外接电表。WDDM 桌面的采样无法排除短间隔内的其他工作。
