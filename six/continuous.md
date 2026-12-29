# 六片段内核的连续测量与双路径复核

**仅完成离线编译、主机演练和模拟故障测试。没有这套内核的设备速率。** [程序](continuous.py) 复用原有 [六槽传输和校验](../validation-20261228/stream_run.py)。[独立计划](stream.json) 只纳入 linear，不改变原有 52 个镜像与此前的筛选记录。

## 跨回执分组的下载顺序

本分支在 [Python](../validation-20261228/stream_review.py) 和 [Node](../validation-20261228/stream_exact.cjs) 的完整设备复算中增加了下载流结束顺序检查。适用于本分支支持的三流设备记录，包括六片段试跑及连续复核。不改动采集程序。另一分支的 [q0 复核器](https://github.com/szp-AI/rtx-5090dv2-fp4-bench/blob/d5292bd71bc652f032fc8d8a1fc4a6c21311fcb3/validation-20261228/stream_review.py)已有自己的下载顺序检查，使用不同的容差。两个版本的来源清单不可互换。

每 16 发封存一次摘要，但封存不会清空设备队列。读回间隔从计算流的结束事件量到下载流的结束事件，可能包含等待并与其他发重叠。不能把各发读回间隔直接相加。计算结束必须按序，下载结束也必须按序。若本发读回间隔较短，本发计算结束可能必须后移，才能让下载结束不早于上一发。

[合成回归](../validation-20261228/test_download_order.py)使用 32 发，发射起点间隔 21 ms。编码在每发起点后 0.15 ms 结束，回收在起点后 62 ms。准备和计算分别为 0.5、20 ms，读回交替为 30、2 ms。原先只检查准备流和计算流时通过。补上下载顺序后，名义时长在第 7 发首次冲突。放宽事件误差后，所有 17 个连续 16 发窗口单独检查都通过，但从首发累计到第 17 发时首次冲突，超出允许时间 0.5115 ms。按分组重置会漏掉这次冲突。本例只测试时序，不含真实设备回执。

沿用原有主机时窗，起点取编码结束时间的 1.01 倍，终点取回收时间的 1.01 倍再加 1 ms。名义检查直接使用事件时长。放宽检查把各事件 t 的下界设为 max(0, 0.99t − 1 ms)，读回上界设为 1.01t + 1 ms。Python 正向求最早结束，Node 反向求最晚可行起点。名义出现冲突就暂停判定，放宽检查只作诊断。名义通过时所用时长也满足放宽区间。这些容差是模型假设，不能校准两种时钟。

离线回归用直接枚举前序约束作第三条路径。1,159 个用例在两种模型下得到相同判断。更新了本分支复核器的摘要，驻留旧版记录须整套匹配，混合新旧复核器的声明会被拒绝。没有因此重新执行任何设备长测。

## 计分范围

每次完整发射的等效运算量为 70,093,866,270,720。实际连续时间从第一份输入编码之前开始，至全部排队任务收尾、逐字比较、读回摘要检查、校验线程退出和末次监控完成为止。单独的设备初始化、前后各五次正确性检查和结果文件写盘在窗口外，均不贡献运算数。每一发都要通过输入回读、缓冲区保护、完整 FP32 逐字对比、预存摘要与分批复核。只按整次运行的正确总量除以完整计时，任何校验失败都不得按剩余部分外推。

- 3352 等效 TOPS 对应平均每发至多 20.911058 毫秒，含传输与校验未被并行覆盖的时间。
- 恰好 1,800 秒时至少需要 86,079 发。每 16 发一批，86,080 发仅允许额外 23,868,909 纳秒。再多 1 纳秒即低于目标。
- 使用两份预先固定的清单，共 172,160 个不同输入。首份到达上限后可以跨到第二份。首次在批次边界观察到接收进度已超过规定时长即停止提交，队列内剩余工作继续计时。不能在结束后另选最有利的片段。

## 为什么要联合核对时钟

同一计算流中的矩阵内核必须按顺序执行。每次提交到主机收到结果的间隔还包括排队，多个这样的间隔可以重叠。旧程序逐行检查事件与该间隔是否相容，无法保证整段相容。

[合成反例](../validation-20261228/test_serial.py) 的两组主机记录完全相同。每组 86,096 发，墙钟 1,800.090 秒。把每发矩阵事件设为 31 毫秒，事件总和为 2,668.976 秒，仍通过旧的逐行计时、停止条件与采样检查。改成 20 毫秒时总和为 1,721.920 秒。新检查只允许后者通过时序关。这里不构造设备回执，未声称任何历史实测存在同样问题。

[Python](../validation-20261228/stream_review.py) 从前往后计算上传和矩阵操作最早可能完成的时间。[Node.js](../validation-20261228/stream_exact.cjs) 用整数从末尾反推最晚开始时间。任意连续一段都必须能够排入主机观测区间。上传可与上一发计算并行。读回时间从本发矩阵结束开始计算，可能包含等待，只用作该发约束，不把多发读回时间直接相加。时钟差异筛查为整条依赖路径一次性放宽主机跨度的 1% 加 1 毫秒，未经计量校准。**验收分母不享受任何宽限。** 两种算法与 515 组直接枚举对照结果一致，包括总和可行但局部无法排入的案例。

## 主机复现

在仓库根目录使用 Windows x64、Python 3.12、NumPy 2.x、Node.js 24 和与原计划匹配的 NVRTC 工具。ROOT、REF、NVRTC 见[短测说明](README.md)。BUILD 为已复核的 R40 宿主库目录。LOCK1、LOCK2 按[原计划](../validation-20261228/stream_plan.json)的 main_manifests 排列，分别以 f2616585 和 0fad0382 开头，各含 plan.json、lock.json、expected.bin。所有结果目录均须为新路径。复现依赖本地构建及封存输入，仓库不含本机 DLL、原始时间序列或设备凭据。

```text
python -I -B validation-20261228/test_serial.py
python -I -B validation-20261228/test_download_order.py
python -I -B six/test_lineage.py
python -I -B six/continuous.py ROOT BUILD LOCK1 LOCK2 --reference REF --compiler NVRTC
python -I -B six/test_continuous.py ROOT BUILD LOCK1 LOCK2
python -I -B six/continuous.py ROOT BUILD LOCK1 LOCK2 --mode host --count 96 --target HOST
python -I -B six/verify_run.py HOST LOCK1 LOCK2
```

预检核对两份完整清单、26 项故障控制、九组控制共 37,601,280 字及 680 块 × 256 线程的机器码。第一、二组使用[混合缩放](reference.json)。新主机演练核对 96 发、401,080,320 个输出字，两套复算一致。另对第一份末尾 16 发、第二份开头 16 发执行[主机模拟传输](test_continuous.py)，完整核对 133,693,440 字。其中四发合计 16,711,680 字也用六片段整数点积复核。修改输出、输入及边界三种错误均被拦截。原有 q0 主机演练的 86,080 发亦通过两条复核路径。所有主机演练的 GPU 运算量为零。

## 设备阶段

以下路径尚未上卡。生产采集完成后，先确认同卡独占、没有其他实验，保留原 400 W 设置及全部监控门限。沿用 c8x64 驻留与轮换对照结果。本候选另需保留 [six/trial.py](trial.py) 生成的合格短测原件 SCREEN。仅在短测显示值得继续时启动试跑，检查全流程吞吐再决定长测。命令不会暂停矿工或更改设备设置。监测争用、超温或错算时终止该次试验。

```text
python -I -B six/continuous.py ROOT BUILD LOCK1 LOCK2 --reference REF --compiler NVRTC --mode pilot --screen SCREEN --target PILOT
python -I -B six/verify_run.py PILOT LOCK1 LOCK2 --release ROOT --screen SCREEN
python -I -B six/continuous.py ROOT BUILD LOCK1 LOCK2 --reference REF --compiler NVRTC --mode duration --screen SCREEN --pilot PILOT --target LONG
python -I -B six/verify_run.py LONG LOCK1 LOCK2 --release ROOT --screen SCREEN --pilot PILOT
```

[最终复核](verify_run.py) 重开短测、试跑与长测原件，核对镜像、输入、输出、监控和文件间引用。设备试跑和长测均检查[窗口内电表进度](progress.md)与 1 秒监控间隔上界。单跑通用复算器只给出本候选的中间结果。混合缩放、驱动容量或时钟不满足预设时保留原件，不能据此宣告通过。
