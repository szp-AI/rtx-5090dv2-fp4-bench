# 如何复核 PRL 数据

只用 Python 标准库和 Node 内置模块。命令均在本目录执行。工作目录参数由本机运行人提供。原始日志可能包含矿池、账户、设备和网络信息。请勿上传这些文件。数值化时间序列仍可能反映使用规律，建议保留在本机。

## 已归档的统计

```text
python -I -B check.py
python -I -B test_prl.py
python -I -B prl_dist.py
```

检查包含整数阈值、128 组带重复时间的区间、无接收时的区间、跨进程空档、旧版以 k 舍入的大额 effort、错误难度和报告计数、同秒回执、功耗上限偏移及系统时钟回拨。effort 不参与有效算力计算。

## 使用本机记录

```text
python -I -B prl_capture.py LOG_DIR UTC_FIRST UTC_CUTOFF filtered.json.gz
python -I -B prl_review.py filtered.json.gz ANCHOR_SECONDS summary.json
node prl_v8.cjs filtered.json.gz summary.json
python -I -B prl_dist.py filtered.json.gz frequencies.json
```

UTC_FIRST 是首个进程第一行时间，UTC_CUTOFF 是最后纳入的日志秒，使用带双引号的 YYYY-MM-DD HH:MM:SS 格式。ANCHOR_SECONDS 从 UTC_FIRST 起算，指定待验收的固定窗口左端。需要至少 24 小时的完整历史和固定窗口开始后的数据。若最后一份硬件报告未过固定窗口右端，固定窗口保留为部分进度。统计以报告时间为边界，事件在同秒发生时用日志序号核对计数范围。所有汇总和频数都是本机回执的估计，不能证明矿池最终结算。

历史窗口结果仅作描述。对固定时长的计数另给出泊松模型的双侧 95% 区间。该模型假定固定曝光下的独立份额发现过程，无法覆盖漏报、系统偏差或设备状态改变。请勿把该区间用于筛选后的最佳窗口。

## 另行核对矿工计数与功耗

可选的 status_observe.py 读取已启用的本机 [PeakMiner 统计接口](https://github.com/peakminer/peakminer/blob/main/API.md)。仅适用于当前版本、单张 D v2 和固定难度。参数省略时只读取一次。指定新 CSV 路径和有限秒数时，每 5 秒读取一次，不修改矿工或系统配置。程序只保存数值，计数回退或连续 6 次读取失败会提前结束。样本内使用哈希率与预计出份额秒数核对难度，允许 0.2% 的乘积相对误差。矿工开发费字段仅作记录，未从接收数中再扣一次。

```text
python -I -B status_observe.py --trace stats.csv --seconds 3600
python -I -B prl_overlap.py filtered.json.gz UNIX_FIRST stats.csv power.csv method.json paired.json
node prl_v8.cjs filtered.json.gz summary.json UNIX_FIRST stats.csv paired.json power.csv
```

UNIX_FIRST 为 UTC_FIRST 的 Unix 整秒值。接口记录须在最后一个进程时段之内。power.csv 和 method.json 是独立的一秒间隔 NVML 采样，列定义见 [prl_overlap.py](prl_overlap.py)。接口和日志来自同一矿工，可检出解析错误，无法充当独立矿池证据。对每次读取，用累计接收序号定位日志，并比较最后份额时间。允许读取与回执落在同一秒，另记按整秒全计时的差异数。

功耗核对按最接近接口请求中点的 UTC 采样配对，容许 750 毫秒偏差，超过范围的不配对。对匹配首末点之间的能量差，采用单调时钟计算平均功率。功耗设定与传感器读数分别统计。采样不是连续电气测量，未采时间不作保证。

