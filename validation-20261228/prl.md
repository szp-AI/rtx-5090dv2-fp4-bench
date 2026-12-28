# 如何复核 PRL 数据

只用 Python 标准库和 Node 内置模块。命令均在本目录执行。工作目录参数由本机运行人提供。原始日志可能包含矿池、账户、设备和网络信息。请勿上传这些文件。数值化时间序列仍可能反映使用规律，建议保留在本机。

## 已归档的统计

```text
python -I -B check.py
python -I -B test_prl.py
python -I -B test_prl_join.py
python -I -B test_prl_join.py --fixtures | node prl_join.cjs --fixtures
python -I -B prl_dist.py
```

检查包含整数阈值、128 组带重复时间的区间、无接收时的区间、跨进程空档、旧版以 k 舍入的大额 effort、错误难度和报告计数、同秒回执、功耗上限偏移及系统时钟回拨。effort 不参与有效算力计算。

## 使用本机记录

```text
python -I -B prl_capture.py LOG_DIR UTC_FIRST UTC_CUTOFF filtered.json.gz --seal PRIVATE_PAD
python -I -B prl_review.py filtered.json.gz ANCHOR_SECONDS summary.json
node prl_v8.cjs filtered.json.gz summary.json
python -I -B prl_dist.py filtered.json.gz frequencies.json
```

上述带封存参数的命令适用于本次测量的本机原始记录。PRIVATE_PAD 为仅存在本机的 32 字节随机值文件。已解压个人包时可直接复核其中的数值记录。省略封存参数可对其他记录做通用的 Python 描述统计，不进入本次项目的正式核验。UTC_FIRST 是首个进程第一行时间，UTC_CUTOFF 是最后纳入的日志秒，使用带双引号的 YYYY-MM-DD HH:MM:SS 格式。ANCHOR_SECONDS 从 UTC_FIRST 起算，指定待验收的固定窗口左端。需要至少 24 小时的完整历史和固定窗口开始后的数据。若最后一份硬件报告未过固定窗口右端，固定窗口保留为部分进度。统计以报告时间为边界，事件在同秒发生时用日志序号核对计数范围。所有汇总和频数都是本机回执的估计，不能证明矿池最终结算。

**累计数支持的记录单列。** 同一进程的累计接收数须单调不减，每个计数均要位于本秒前后日志计数允许的范围。以最后一条累计报告的数值为界，多出的接收另列为缺少佐证。同秒也按计数顺序处理。日志原值不删除。完整窗口使用有佐证的份数判定。若原始数到了 3,837，缺少佐证的份数会改变结论，则标记待核。前期冻结的历史频数表仍是当时原始日志口径。

历史窗口结果仅作描述。对固定时长的计数另给出泊松模型的双侧 95% 区间。该模型假定固定曝光下的独立份额发现过程，无法覆盖漏报、系统偏差或设备状态改变。请勿把该区间用于筛选后的最佳窗口。

## 另行核对矿工计数与功耗

可选的 status_observe.py 读取已启用的本机 [PeakMiner 统计接口](https://github.com/peakminer/peakminer/blob/main/API.md)。仅适用于当前版本、单张 D v2 和固定难度。参数省略时只读取一次。指定新 CSV 路径和有限秒数时，每 5 秒读取一次，不修改矿工或系统配置。程序只保存数值，计数回退或连续 6 次读取失败会提前结束。样本内使用哈希率与预计出份额秒数核对难度，允许 0.2% 的乘积相对误差。矿工开发费字段仅作记录，未从接收数中再扣一次。

```text
python -I -B status_observe.py --trace stats.csv --seconds 3600
python -I -B prl_overlap.py filtered.json.gz UNIX_FIRST stats.csv power.csv method.json paired.json
node prl_v8.cjs filtered.json.gz summary.json UNIX_FIRST stats.csv paired.json power.csv method.json
```

UNIX_FIRST 为 UTC_FIRST 的 Unix 整秒值。接口记录须在最后一个进程时段之内。power.csv 和 method.json 是独立的一秒间隔 NVML 采样，列定义见 [prl_overlap.py](prl_overlap.py)。接口和日志来自同一矿工，可检出解析错误，无法充当独立矿池证据。对每次读取，用累计接收序号定位日志，并比较最后份额时间。允许读取与回执落在同一秒，另记按整秒全计时的差异数。

## 时钟回拨修正

早期版本把所有记录按 UTC 排序取近邻。回拨 11 秒后，即使 5 个查询都有近邻，最后一个近邻也可能来自更早的位置，导致区间被缩短并漏掉一次模拟的 350 W 读数。旧版 Node 程序只复核相同时长、相同能量差的某段记录，不能排除选错首尾。该缺陷涉及两条时间序列的对齐，未改变按固定日志窗口统计份额的代码。

新版复核需要同一份静态 CSV 和 method.json，正在增长的文件先复制快照再复核。Python 在每个连续区间内分别查找。Node 独立按 UTC 秒建立候选桶，使用 BigInt 保留纳秒，并逐个核对配对位置摘要、原始读数摘要、区间与能量。Node 使用支持 JSON.parse 源文本上下文的版本，已用 24 验证。

- 无条件核查整张 NVML 表的两项功耗设定，主结果 `limit_deviations` 计入所有行。额外记录所有候选前后各扩一行后的范围。用于平均功率的能量差始终除以单调时钟的时长。读数与限额分别计算。
- 两张表分别按原始采样顺序切段。UTC 非递增或某一步 UTC 与单调时钟增量之差超过 50 毫秒就分段。用请求中点前后 750 毫秒查找，拒绝跨段多解、等距、倒序或重复使用同一采样点。长间隔、漏采或分段会打断连续配对。
- 仅在全部请求有效且配对唯一、有序、无缺号并在同一段时才报告配对范围的整体平均功率。充分条件未满足时，保留各段与整表读数，配对平均值留空。`aligned_samples_at_400W` 仅指已捕获样本，采样计划是否收齐另见 `power_capture.full_sequence`。二者均不证明采样点间的电气情况，也不能把重叠时段外推至一整天。
- 实际采样间隔也须核对。任何两次相邻板卡能量查询的最宽间隔达到 2 秒时，该范围不作连续覆盖解读。相邻接口请求的起止跨度须小于 10 秒。上限核对还须完整首路的间隔都过关。若编号 31 推迟到第 35 秒，即使 8 个接口查询都能配对也不会误判为连续。
- [334 个合成场景](test_prl_join.py)含回拨 11 秒、一次 350 W 偏移、时钟前跳、界限相等、查询失败、漏采、配对歧义及重复。新程序保留 350 W 偏移并拒绝该次连续配对。另有 334 次汇总篡改拒收测试。

