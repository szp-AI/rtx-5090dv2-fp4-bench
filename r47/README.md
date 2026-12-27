# R47 · 能否在同一次采集里观察矩阵执行和就绪状态？

**GB202 的通用规划结果给出一个可行的单次范围采集组合。** 在同一范围内，可计划同时累计经过周期、活跃周期、Tensor 指令执行数、就绪线程束和等待线程块屏障的线程束。把这五个字段的顺序全部打乱，120 种排列的结果一致。这个组合规划成 PM 时间采样时需要三次，不能用于该接口要求的单次采样。[NVIDIA CUPTI 13.3 主机接口](https://docs.nvidia.com/cupti/13.3.0/api/group__CUPTI__PROFILER__HOST__API.html) · [PM 采样条件](https://docs.nvidia.com/cupti/13.3.0/main/main.html)

**范围累计无法定位 [R46](../r46) 每个长间隔的原因。** Tensor 指令执行总数没有逐时刻的发射信息。屏障等待字段的含义是等待同一线程块的其他线程束。[原打点代码](../r38/DV2-Frontier/locality.cu) 的 `__syncwarp()` 作用在同一线程束内部。因此无法用这个字段直接量化打点处的同步开销。即便重新测量得到零，也不足以排除打点扰动。[CUDA 同步函数](https://docs.nvidia.com/cuda/cuda-programming-guide/05-appendices/cpp-language-extensions.html) · [Nsight Compute 计数器说明](https://docs.nvidia.com/nsight-compute/ProfilingGuide/)

## 范围与方法

只加载已核对版本的本机 NVIDIA CUPTI 13.3.35 主机接口。没有创建 CUDA 上下文、加载内核、应用采集配置或操作矿工。未使用具体设备的计数器可用性镜像，故结果不证明具体设备可执行。没有新增算力、功耗或持续达标数据。

每个组合创建独立主机对象，添加指标，生成配置到内存，读取所需采集次数，再释放对象。仅保存配置的字节数与采集次数，不分发库、头文件和配置镜像。两个全新进程的 1,916 条规划结果逐字节一致。已有的 [另一套主机实现](../k780_counter_plan.py) 也在本机逐条核对了全部次数和字节数。

## 对照结果

前两列固定为 E 和 A，在 T、R、B、P、W、I、L、M、S 中任选，得到 512 个组合。另测完整五项排列、逆序、不同等待字段和另一粒度的矩阵计数，去重后每种模式 958 个组合。

| 规划内容 | 范围采集 | PM 时间采样 |
|---|---:|---:|
| 512 种中可单次采集 | 104 | 10 |
| 含 T 和 R 的 128 种中可单次采集 | 7 | 0 |
| 五项 EATRB 的全部 120 种排列 | 均为 1 次 | 均为 3 次 |
| EATRB 的配置字节数 | 1,776 | 5,224 |
| 128 种完整逆序后次数发生变化 | 9 | 0 |
| EATRPWI 所需次数 | 2 | 4 |
| EATRBPWI 所需次数 | 2 | 5 |
| EATRBPWILMS 所需次数 | 4 | 9 |

七个单次范围组合为 EATR 或 EATR 加 B、P、W、I、M、S 中的任意一项。九个顺序敏感的组合改成逆序后均少一次，仍至少需要两次。这个结论只覆盖实际枚举过的组合和顺序。查过的三个内置 PM 预设分别有 246、205、367 个条目，按完整名称分量比较，这 17 个指标均无精确同名项。部分条目涉及其他 Tensor 指标，统计含义不能直接等同。

### 与已有数据的关系

R38 的 34 个 occupancy 范围使用 E、A、R、P、W、I，另 34 个 tensor 范围使用 E、A、T、P。两组在实机上分别完成了单次采集，彼此独立。R47 不会把两组相同行号的指标合并成一次测量。

如果以后有新的候选内核通过性能筛选，应先用该设备的可用性镜像复核规划次数，再评估实际采集完整性。如果重点在 Tensor 执行管线，可先考察 EATRP 或 EATRM。若重点是线程块屏障，才使用 EATRB。对单束同步开销，需要保持逻辑工作量、输出及数据访问方式一致的配对试验，同时报告测量扰动。

| 符号 | 指标基名，均取 sum |
|---|---|
| E、A | `sm__cycles_elapsed`、`sm__cycles_active` |
| T、R | `sm__inst_executed_pipe_tensor`、`smsp__warps_eligible` |
| B、P | `smsp__warps_issue_stalled_barrier`、`sm__pipe_tensor_cycles_active` |
| W、I | `smsp__warps_active`、`sm__issue_active` |
| L、M、S | `smsp__warps_issue_stalled_` 后接 `long_scoreboard`、`math_pipe_throttle`、`short_scoreboard` |

全部 17 项名称、硬件单元和计量单位见 [规划记录](schedule.json.gz) 与 [指标定义](plan.py)。其他等待字段包括内存屏障等待和固定延迟依赖等待，不等于线程束内部同步等待。

## 复算

在当前目录用 Python 3.12 执行。仅读取本轮材料和相邻的 R38 记录，标准库即可。

```text
python -I -B audit.py
python -I -B test_plan.py
```

可选的原生复核需要 Windows x64 和本地可信的匹配版本 CUPTI。把以下命令的目录参数换成本机现有的工具目录。第二个参数必须为新文件，程序拒绝覆盖现有结果。

```text
python -I -B plan.py CUPTI_DIRECTORY rerun.json.gz
python -I -B presets.py CUPTI_DIRECTORY
```

比较解压后的 JSON 字节与本轮 [主机配置统计](schedule.json.gz)，并核对 [预设集合摘要](presets.json)。复算通过只表示规划结果相符。
