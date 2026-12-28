# 生产算力和整日能耗如何核对

[份额和表显](prl_day.py)与[双路功耗](power_window.py)分别复算。只读取已经存在的文件。两种证据适用的时间范围不一定相同，额外窗口不能替换事先指定的主窗口。

## 固定 24 小时

主窗口按预定开始时间，左开右闭，共 86,400 秒。份额工作量为 2⁵³，400 TH/s 的最少本地接收数为 3,837。配对的追加窗口延后 **2,355 秒**，起点位于首路功耗采样开始之后。两个窗口共用 84,045 秒，不能当作两次独立试验。两组计数之差必须等于末尾增加的 2,355 秒减去开头移出的 2,355 秒。另从主窗口右端向前每隔 86,400 秒切分，纳入所有完整的互不重叠区间，包括停机时长。存档统计可以对外匿名复算时，按数值排序而不公开时间序列。

用本机日志中的接收数计算速率。另算每小时的分布，检查是否只有短时高读数。表显按同进程中相邻报告之间的持续秒数加权。将目标与接收速率的差额列为以下四项，按 TH/s 表示。

1. 目标减去表显均值。
2. 表显均值乘以没有可配对表显记录的时长占比。这是假设这一段能维持同样表显时的参考量，缺失期间不能据此直接判停机。
3. 有表显的记录累积工作量减去所有已记录回执的工作量，再除以全时长。这个余量可能为负，包含份额随机性、覆盖范围差别以及未单列的开销。没有独立证据时不归因于网络或费用。
4. 已记录的过期及无效份额折算速率。将这些全部改为接收也只会补回这一项。连接关闭记录不当作份额。

以上四项按定义相加等于差额。核算中没有再从已接受份额扣费。[PeakMiner 接口](https://github.com/peakminer/peakminer/blob/main/API.md)能报告费率，不能验证矿池结算。若作一个假设，只有 2% 的固定损失，那么净速率 400 TH/s 对应总速率 408.16 TH/s。在另一项独立假设下，按固定强度的泊松过程估算，要使随机一天至少获得 3,837 个回执的概率为 95%，长期平均接收速率需约 410.69 TH/s。这些都是规划值。实际日验收线仍为 400 TH/s。

## 两条功耗记录

首路采样间隔 1 秒，计划长度 84,600 秒。第二路使用相同的只读 NVML 采样器，间隔 999,713,000 纳秒，使采样相位逐步错开。采集过程不启动 CUDA。查看 [NVML 查询说明](https://docs.nvidia.com/deploy/nvml-api/latest/api/group__nvmlDeviceQueries.html)和[功率计说明](https://docs.nvidia.com/deploy/nvidia-smi/index.html#gpu-power-readings)。

- 逐条检查设定和执行两项功率限制、序号、温度、时钟、传感器与累计能耗。完整覆盖要求原始文件均收齐，无丢行，两路内相邻能耗查询间隔都小于 2 秒。设置为 400 W 不保证任一时刻的瞬时板卡功率都不超过 400 W。
- 两路共用本机单调时钟，但文件中的时刻均相对各自起点。用同一系统的 UTC 近邻换算两路起点差。UTC 回拨或相对单调时钟的单步变化超过 50 毫秒时切段，跳过歧义点，不跨断点排序。对每个有效近邻的换算值假设 50 毫秒误差范围，求所有范围的交集，交集为空则不能合并。该容差是分析假设，不代表系统的标称精度。
- 两路累计能耗也分别减去了自己的初值。假设同一设备在驱动未重载的情况下使用同一单调累计能量计。对每个第二路读数，查找在所有可能起点差下仍保证早于它、晚于它的第一路读数。能量顺序提供初值差的上下界。取全部约束的交集。不会把两份重叠能耗直接相加。
- UTC 日的起止时间都取前后真实采样点包围，由累计能量差和单调计时区间给出均值范围。另从第一个起点之后的确定读数开始，取恰好 86,400 单调秒再核对一次。实际结果需同时报告两种时间，不能把 UTC 校时增加的时间无条件当作额外的有效工作量。
- 范围只表示这一组假设下的计时与采样误差，不能代替外接电表精度，也不包含整机电耗。原始功耗表、单调时间、UTC 时间与账户资料不公开。只在本机使用。

## 86,400 秒内回执与板卡能耗的对应关系

[配对程序](coincident_day.py)使用上述单调时钟区间的同一次起点能量读取。终点取严格早于、严格晚于 86,400 秒的相邻读取，边界两侧都检查时钟连续性。对日志里以整秒记录的 t，先假设事件发生在从 t 到下一秒的左闭右开区间。只把必然完全落在窗口里的回执计入下界。与窗口有可能相交的回执全部计入上界。另将每个日志区间前后各放宽 1 秒和 5 秒比较。若遇到端点附近时钟跳变或无法确认先后，程序停止计算。时钟假设只能检验误差敏感性，不能保证日志及时落盘或回执真实入账。

每 TH 板卡焦耳数的下界用最小板卡能量除以最大接收工作量，上界反过来。以 400 W 平均功耗运行至 400 TH/s 时为 1 J/TH。能量计指向显卡，回执带有随机波动，无须再按费率扣减。上述数值与固定挖矿窗口分别列出，不用来替换它。

```text
python -I -B test_coincident_day.py
python -I -B test_joint_files.py
python -I -B coincident_day.py elapsed.json --from-traces filtered.json.gz EPOCH CAPTURE_A CAPTURE_B UNIX_SECOND_2 power-day.json
node coincident_check.cjs filtered.json.gz EPOCH CAPTURE_A CAPTURE_B UNIX_SECOND_2 power-day.json elapsed.json
```

EPOCH 为本地日志相对时标的 Unix 秒原点。第二个测试在临时目录内验证模拟日志、两路含校时的功率记录及损坏的计数。Node 端以 BigInt 逐秒独立求和，需 Node.js 24 或兼容的较新版本。

## 离线检查

```text
python -I -B test_day.py
python -I -B test_power_window.py
python -I -B test_power_window.py --cases | node test_power_independent.cjs
python -I -B prl_day.py days.json --source filtered.json.gz --fixed OFFSET_1 --additional OFFSET_2
python -I -B power_window.py CAPTURE_A CAPTURE_B --unix-second UNIX_SECOND_2 --out power-day.json
node power_independent.cjs CAPTURE_A CAPTURE_B UNIX_SECOND_2 power-day.json
```

前三条命令只用模拟记录。主、追加窗口的偏移从第一份原始日志开头起算。功耗命令使用追加窗口的 Unix 整秒起点。每个功耗目录需包含完整的 `method.json` 和 `power.csv`。采集器源码分别为 [nvml_observe.py](nvml_observe.py) 与 [power_extend.py](power_extend.py)，采样前须备有足够的时间。Python 校准按完整计时段搜索，Node 按整数秒桶核对，独立逐条扫描两路能量计。
