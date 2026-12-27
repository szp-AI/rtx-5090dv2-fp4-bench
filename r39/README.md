# R39 · K780 计算、摘要与结果筛选

**同卡留出复测未观察到提升。** 在 RTX 5090 D v2、400 W 上限、驱动 595.79 上，候选 `r29both` 的合并墙钟吞吐为 274.3759 TMAC/s，上游基准为 274.5969 TMAC/s，相差 −0.0805%。两组测试中一次低、一次高，不足以支持替换生产程序。

本实验只计算公开代码的 K780 内核。每次处理固定合成矩阵，执行原有归约、带密钥的 BLAKE3 摘要、阈值判定和组号写回。没有连接矿池或提交份额。矩阵构造、主机作业调度、剩余行的其他内核、证明生成及网络都在计时范围外。TMAC/s 计每秒万亿次乘加，不能当作 PRL 接收算力。完整矿工的本地记录与稀疏 FP4 测试见 [R38](../r38/README.md)。

## 从记录复算

仓库根目录下使用 Python 3.12 即可，以下命令只需要标准库。

```powershell
python -I -B r39/audit_full.py
python -I -B r39/test_audit.py
```

[复算器](audit_full.py) 读取 [测试记录](hot02.json.gz)，核对 [清单](SHA256SUMS)、机器码标识、顺序、工作量、计时、已核对的输出摘要、控制测试及遥测。43 个测试覆盖一次正常复算、首次中止和 41 种记录破坏。只有保存下来的摘要和统计量可直接复核。所有设备输出未随包分发，记录也不构成独立的设备来源认证。

## 过程和结果

编译选项为 SM120a 和 ptxas -O1。使用 [原始 K780 及其子模块](https://github.com/pushsoftnow/blackwell_pearl_miner/tree/fd42725368988a4674278f2d8bfb3ea4f3cb4eb3) 与本仓库 R26、R29、R32 补丁。NVRTC 包装代码用寄存器数组适配了少量 CuTe 容器接口。摘要函数来自原子模块，CPU 用 [blake3 1.0.12](https://pypi.org/project/blake3/1.0.12/) 交叉验证。合成算例的固定公开参数与生产环境无关。

- [20 个编译记录](compiled_local.json) 包含 10 个测速镜像及 10 个全摘要诊断镜像。测速镜像去除 1 个正文相同项和 2 个发生寄存器溢出的项，余 7 个各有 480 个静态 IMMA 指令位置。诊断镜像仅检查结果。
- 每发为 170 个线程块、每块 256 线程、每块 16 个分块。每个分块计算 160 × 256 × 65,536 个整数乘加，合计 7,301,444,403,200 MAC。每份输入有 696,320 个 64 字节消息，前 8 字节在各自输入内无重复。四套不同矩阵分别筛出 13、15、7、5 个组号。每套矩阵在该窗口内重复使用。
- [CPU 参考](dense_fresh.py) 按 K=128 切分。值域 1 至 127，每段点积至多 2,064,512，能由 FP32 精确表示，累计使用 32 位无符号整数。四套数据各抽 7 个分块以 FP64 交叉核对。随后 [标准库绑定](reference_full.py) 生成每条消息的 32 字节摘要，独立检查组号和阈值。
- [首次试验](hot01.json.gz) 在检查第七个版本时中止，零计时窗口。`r32map` 把物理线程束 4、5 与 6、7 对调，诊断镜像按物理顺序写出。首版读取器按逻辑顺序直接比较。重跑只在主机诊断端按 0、1、2、3、6、7、4、5 还原顺序。两次编译镜像与输入均相同。首次失败时没有保存该版本的原始数组，重跑通过物理与逻辑双向映射复核。
- 完整重跑共 18 次全摘要检查，逐字节比较 12,533,760 条结果，另测停止标志、组号集合、数量、未用空间及前后保护区。全部 3,520 次窗口内启动包含预热和筛选，每发单独读回结果，计时四窗共 3,168 发和 19,008 个组号。全摘要检查与测速分开，测速镜像仅写回筛选结果。

### 筛选

两组输入各随机排列再反序，7 个版本每个共计 16 发。按总工作除以总墙钟时间，取上游以外墙钟最高的版本进入未用输入复测。毫秒级开销很容易改变这一排名。

| 版本 | 墙钟 TMAC/s | CUDA 事件 TMAC/s |
|---|---:|---:|
| 上游 | 274.764 | 283.637 |
| r26p4 | 272.617 | 283.660 |
| r26v4 | 277.061 | 283.558 |
| r29ahead | 270.461 | 283.422 |
| r29both | 277.614 | 283.432 |
| r32packet | 275.138 | 281.848 |
| r32map | 275.739 | 282.102 |

### 留出复测

| 新输入与顺序 | 版本 | 墙钟秒 | 墙钟 TMAC/s | 事件 TMAC/s | NVML 能耗差折算 W |
|---|---|---:|---:|---:|---:|
| 1 先 | 上游 | 21.0476 | 274.746 | 283.263 | 400.29 |
| 1 后 | r29both | 21.0883 | 274.216 | 282.848 | 399.41 |
| 2 先 | r29both | 21.0637 | 274.536 | 283.043 | 400.03 |
| 2 后 | 上游 | 21.0705 | 274.448 | 282.960 | 397.85 |

每个窗口预热至少 1.5 秒后独立计时至少 21 秒，正式窗口各 792 发。每 4 发同步并读回 4 份筛选结果。墙钟保留清空、检查、同步、监控及窗口内等待。CUDA 事件只围住成组启动。汇总时按总工作量除以总时长，不能拼成连续长测。Windows 新增非计算引擎行共触发 4 次复查，均通过，未从窗口剔除任何等待。

功耗为驱动设定及 NVML 读数。每窗以端点能耗差折算均值，另用每批之前的功率读数作梯形积分估计。两者同源，单窗略高于 400 W 的读数保留。这里没有独立电表，也不进行功耗资格认证。采样无法排除桌面进程的瞬时干扰。

## 从源代码重建

完整分支需包含 R37 父版本。从仓库根目录执行下列命令，使用 Windows x64、Git、CPython 3.12、NumPy 2.5.5。临时工作区必须全新并位于仓库外。按 [wheel 哈希](requirements.txt) 安装的 blake3 只写入该目录。完整 CPU 参考需要约 170 MiB 缓存。

```powershell
$lab = Join-Path ([IO.Path]::GetTempPath()) ('dv2-r39-' + [guid]::NewGuid().ToString('N'))
python -I -B r38/prepare_lab.py (Join-Path $lab 'g1')
Copy-Item -LiteralPath r39 -Destination $lab -Recurse
foreach ($dir in @('DV2-P0','DV2-Next','DV2-Run')) {
    Copy-Item -LiteralPath (Join-Path 'r38' $dir) -Destination $lab -Recurse
}
Push-Location $lab
python -I -B -m pip install --no-deps --only-binary=:all: --require-hashes -r r39/requirements.txt --target r39/lib
python -I -B r39/dense_fresh.py --compute
python -I -B r39/verify_cpu.py
Pop-Location
```

[独立校验](verify_cpu.py) 从源矩阵重新生成摘要，按 R32 补丁的公式从逻辑位置写到物理位置，交叉检查两种顺序的摘要。它不会调用 CUDA。

如需重编译，令 `$up` 指向上面固定提交的完整检出，含 `third_party/pearl` 子模块。`$tools` 指向与 R38 工具指纹一致的 NVRTC 13.2 工具目录。第三个位置参数沿用父版本接口，本实验从本地合成输入。命令仅执行编译、CPU 和文件检查。

```powershell
Push-Location $lab
$toolArgs = @((Join-Path $up 'kernels/kernel780.cu'), (Join-Path $tools 'nvrtc64_130_0.dll'), $lab, (Join-Path $tools 'cuobjdump.exe'))
python -I -B r39/full.py @toolArgs
python -I -B r39/audit_full.py
python -I -B DV2-P0/rebuild_pair.py $tools --save
python -I -B r39/full_trial.py @toolArgs
Pop-Location
```

只有额外显式给 [试验程序](full_trial.py) 提供 `--device` 和未占用的新输出文件，才会请求独占短测。该选项限定本次型号、驱动和功耗上限。代码不含矿工控制、联网提交或修改功耗、频率的操作。公开材料不含可执行镜像、设备标识、账户或生产原始日志。
