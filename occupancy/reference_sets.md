# 从公开合成计划复原两份数值清单

[采集分支 ea6af2d](https://github.com/szp-AI/rtx-5090dv2-fp4-bench/tree/ea6af2df3c3719bbfba2e0794e6be0f2c4b63f21)公布了两份数值清单的摘要与生成源码。这里补充 Linux 离线复现路径。只用公开的两个计划重算输入与预期输出，无需访问原主机上的清单、私有日志或 GPU。

## 校验范围

两份清单各有 86,080 项，每 16 项形成一页，每页 1,088 字节。每份完整文件 5,853,440 字节。重新生成后，两个 SHA-256 均与采集前约定值一致。

| 文件 | 计划 | SHA-256 |
|---|---|---|
| ref0.bin | r40/plan.json | 0fad038244540010589cc32f3c7e6511112baef706eaf1a3dec37a84390e2f39 |
| ref1.bin | r66/plan0.json | f261658574d89569f1da88e3dc94a2ed90aea4a45bef56168f05e0fa4d082344 |

按下表取实际使用的部分。编号从零开始，右端不含。短测包括准备段，各臂按设计重复的同一输入只统计一次。没有把计划中未执行的后缀记作已完成。

| 记录 | ref0 区间 | ref1 区间 | 不同输入数 |
|---|---|---|---:|
| R66 长测 | 无 | [0, 57568) | 57,568 |
| R70 四臂 | [0, 400) | 无 | 400 |
| R73 两轮四臂 | [81920, 82448) | [81920, 82448) | 1,056 |
| R74 试跑 | [2048, 3072) | [58000, 59024) | 2,048 |
| R74 长测 | [4096, 63040) | 无 | 58,944 |

这五组共 7,501 页。按位置、输入摘要和预期输出摘要分别检查，均有 **120,016 个不同项**。这支持在上述范围内区分回放与重复采集。不同摘要不代表矩阵元素统计独立。R66 和 R74 处于不同运行时段，输入也没有逐项配对，不能用这两次长测的差值单独估计读回调度的因果效应。

- R70 的 25 页及 R73 的两组各 33 页与公开固化页逐字节相同。
- R66 采用自己的设备回执上下文。原 Python 和 Node 分别重建 3,598 组共 5,987,072 字节，核对全程摘要。R66 公开带状记录缺少完整逐发取回时序，不能据此重放 R74 的六事件检查。
- R74 两种原版复核对试跑 128 组与长测 3,684 组分别复原逐组回执及全程摘要，长测的原判定为未达标。试跑没有长测判定。位置交集另以 Python 集合和 [Node](reference_sets.cjs) 按整页反查、摘要排序比较核对。

这些检查验证预期的数值内容与公开回执相容。复原文件依据同一份公开算法，无法证明设备身份、实际执行或每个现场输出字。没有新增硬件试验，也没有将 CPU 复原耗时计入设备成绩。

## 使用方法

保留两份独立检出。以下从本分支根目录运行，MEASURE 代指上面的采集提交根目录，OUT 代指证据目录之外的新目录。使用 Linux x86-64、Python 3.12、NumPy、GCC 和 Node.js 24。沿用原 CPU 特性要求，需 AVX2、POPCNT、BMI2、AVX512F 和 AVX512VPOPCNTDQ。完整生成需要处理约 5 TB 的输入和参考输出字节，按页计算，只保存两份约 5.6 MiB 的清单。宜在独立 CPU 主机执行。

~~~text
python -I -B occupancy/rebuild_refs.py MEASURE OUT --workers 2
python -I -B occupancy/rebuild_refs.py MEASURE OUT --spot
python -I -B occupancy/reference_sets.py MEASURE OUT
node occupancy/reference_sets.cjs MEASURE OUT
~~~

[生成工具](rebuild_refs.py)在导入、编译前校验两份计划与 R40 源文件。只在临时目录把 Windows 导出声明处理为空，生成供 ctypes 使用的本机共享库。由于 NumPy 的特性表可能省略 BMI2，临时副本从 Linux 的 CPU 标志核对原特性列表。没有改动矩阵生成、参考算法或分帧逻辑。每份计划执行原 13 项负控，每 4,096 项的起点和末项另做解码计算与逐字比较。已有文件只校验，不覆盖。选项 --spot 要求两个完整摘要匹配，再逐份重算六个指定页。

[集合复核](reference_sets.py)独立检查登记范围、短测固化页和 R74 全程摘要。仍需原版程序检查完整回执、时序及监控。尤其注意 **R66 的两个参数顺序与 R73、R74 相反**。

~~~text
python -I -B MEASURE/r66/verify66.py
node MEASURE/r66/ranges.cjs
python -I -B MEASURE/r66/rebuild66.py MEASURE/r66/summary.json OUT/ref1.bin OUT/ref0.bin
node MEASURE/r66/rebuild66.cjs MEASURE/r66/summary.json OUT/ref1.bin OUT/ref0.bin
python -I -B MEASURE/r70/verify70.py
node MEASURE/r70/independent70.cjs
python -I -B MEASURE/r73/verify73.py
node MEASURE/r73/independent73.cjs
node MEASURE/r73/independent73.cjs --binding OUT/ref0.bin OUT/ref1.bin
python -I -B MEASURE/r74/verify74.py OUT/ref0.bin OUT/ref1.bin
node MEASURE/r74/check74.cjs OUT/ref0.bin OUT/ref1.bin
python -I -B MEASURE/r74/streams74.py --verify
node MEASURE/r74/streams74.cjs
~~~

本次完整生成使用同一计算流程的七线程工作版本。发布版封装另以单线程和三线程核对选定页，并在生成后用 --spot 复验两份清单。发布内容限源码、统计和公开计划指纹。
