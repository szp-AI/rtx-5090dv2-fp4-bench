# R107　从短测晋级到连续 1,800 秒的稀疏 FP4 验收

**主机参考数据与验收程序。尚无本轮 GPU 成绩。** 此处记录的是单卡稀疏 FP4 矩阵任务，FP32 累加和回读。只在设备实际执行后才报告稠密等效 TOPS。不能换算成 PRL 回执速度。

## 达到 3,352 TOPS 需要完成多少任务？

一份任务有 4,177,920 个 FP32 结果，每个位置累加 65,536 轮 K128。按一次乘加计两次操作，合计 70,093,866,270,720 次稠密等效操作。每份需发出 2,139,095,040 条对应矩阵指令。短测用硬件计数复核。长测沿用相同二进制与形状，按已验证任务量计数，不声称对每一份都采了硬件计数。

固定 1,800 秒内至少需要 86,079 份已核验的回执。实际队列每 16 份作出一次是否继续的决定。第一次在分组边界达到 1,800 秒就停止追加，随后等待队列清空。两端都计入耗时，包含启动队列、生成输入、上传、计算、回读、对照、顺序签收、收尾与最后一次设备检查。对整段时长用整数比较，末尾多用 1 ns 也不能舍去。

| 相对 1,800 秒多用的时间，含两端 | 整段至少完成 |
|---|---:|
| 0 至 23.868909 ms | 86,080 份 |
| 23.868910 至 358.445836 ms | 86,096 份 |
| 358.445837 至 693.022763 ms | 86,112 份 |
| 693.022764 至 1,027.599691 ms | 86,128 份 |
| 2,700.484328 至 2,999.999999 ms | 86,224 份 |

[limits107.py](limits107.py) 给出全部十档。3 秒及以上越界直接拒绝。另按已完成签收的时刻，对整段内所有整数纳秒起点的左闭右开区间逐档计数，窗口为 1、10、60、300、900、1,800 秒。固定半小时窗口和完整墙钟各自判定，分别报告最差、最好、首次出现的位置和达标起点数。能耗与功率覆盖需通过 [R74](../r74) 的核查，监控最大间距不超过一秒。缺失或中断的任务不能用峰值补齐。

## 哪些程序可以入选？

| 来源 | 配置 | 不同程序 | 入选所需证据 |
|---|---:|---:|---|
| [R93](../r93) | 18 | 6 | R97、R83、首名的两轮确认 |
| [R96](../r96) | 6 | 6 | R97 与同配置的实测对照 |
| [R101](../r101) | 6 | 6 | 内含逐地址验证的设备记录 |
| [R106](../r106) | 8 | 2 | 内含 R105 前缀和跨段验证的设备记录 |

逐份复核提供的原始回执。不能只提供一个排名。只对各来源已经通过原定晋级规则的配置排序。每个时钟合计 48 份，先比较三个合计中的最大值，再比较外层墙钟、启动次数、来源编号和标签，按升序只取一个。保留输入来源清单，未提供的系列没有排名。未通过的程序不进入候选池。实际设备的驻留容量须与原记录吻合。

按各方案合计 102 项比较。在每次当前分配公平且不可预知、零假设下命中概率至多为一半的条件下，144 次至少命中 95 次的单侧尾概率乘以 102 约为 0.00802。降低到 94 次会超过 0.01。这个上界不要求各项比较彼此独立。日志不能独立证明随机分配，统计筛查也不能代替持续运行。

## 新输入和独立核验

两套合成输入各 86,080 份。与 R40、R66 两套旧输入合并，344,320 个输入摘要互异，344,320 个输出摘要也互异。生成结果保留在本地。对每套新输入分别执行 [R88](../r88) 的打包操作数解码、499 项故障检查和 7 份直接交叉检查。全部新输入合计 719,270,707,200 个 CPU 结果，92,066,650,521,600 个标量点积项。逐份检查输入及结果摘要，每组核对连续原始输出摘要和输入索引。每个位置的 128 项参考点积与设备重复累加的工作量分开计算。

| 阶段 | 每套索引，含首尾 | 两套合计 |
|---|---|---:|
| 主机演练 | 0 至 31 | 64 |
| 设备短测 | 32 至 1,055 | 2,048 |
| 设备长测可用 | 1,056 至 86,079 | 170,048 |

两套数据每 16 份交替，按需顺序取用。沿用 6 个缓冲槽、最多 3 份待收回的计算和延后回读。设备短测的完整墙钟必须严格高于 2,311.7824 TOPS，等价于最多用 62,095,912,713 ns，并通过监控检查。长测重新读入同一份选择和短测记录。每次分段提交的参数、段数、模块摘要和所有最终结果必须吻合。阶段之间若发生只在计时中临时出现又自行恢复的错误，末尾回读仍可能漏检，见 [R106](../r106) 的故障试验。

## 无显卡复算

在本目录运行，使用同一分支的依赖目录。Python 用有理数求整段临界点，Node 用整数二分法复算每个临界点。主机模拟对 38 种配置检查 231 次调用和 608 项拒绝路径。合成计时故障测试拒绝 174 处改动，另与 1,128 次逐起点直接计算对照。两种长度的模拟均带测试标记。

```text
python -I -B -S limits107.py --verify
python -I -B -S route107.py
python -I -B -S audit107.py --verify
python -I -B -S mock107.py
python -I -B -S test107.py
node --permission --allow-fs-read=.. check107.cjs --plans
node --permission --allow-fs-read=.. check107.cjs --policy
python -I -B -S test107.py --pipe | node --permission --allow-fs-read=.. check107.cjs --pipe
```

要从头生成清单，可用下列命令导出 R40、R66 和两套新数据的固定计划。按 [R40](../r40) 编译可信的本地主机引擎，将相应的 plan 文件传给 preseal.py。四份计划均可从源码运行生成，耗时较长。A、B 各自含 plan.json 和 expected.bin。OLD0、OLD1 分别指向两份旧清单的 expected.bin。打包解码核对另需 R88 的本地向量解码库，冻结版本检查库文件摘要。命令行中的路径请替换成本地实际路径。

```text
python -I -B -S limits107.py --export PLANS
python -I -B ENGINE/preseal.py OLD_A PLANS/r40.json
python -I -B ENGINE/preseal.py OLD_B PLANS/r66.json
python -I -B ENGINE/preseal.py A PLANS/new-a.json
python -I -B ENGINE/preseal.py B PLANS/new-b.json
python -I -B -S fresh107.py --verify A B OLD0 OLD1
node --permission --allow-fs-read=.. check107.cjs --decks A/expected.bin B/expected.bin OLD0 OLD1
python -I -B decode107.py A HOST_DLL LANE_DLL --verify physical107a.json
python -I -B decode107.py B HOST_DLL LANE_DLL --verify physical107b.json
```

## 主机演练和受控设备入口

Windows x64、NumPy 与前述参考文件，编译阶段使用各短测冻结的 NVRTC 环境。公开文件不含可执行库。先在主机本地生成缓存并通过演练。后两条设备命令要求用户授权、独占空闲卡、对应的真实设备验证和晋级记录。所有采集输出使用新路径，保留功率和频率设置。以下仅示范 R106 一项已经晋级的情形。

```text
python -I -B driver107.py --build NVRTC_DIR CACHE
python -I -B run107.py A/expected.bin B/expected.bin --engine ENGINE --host host.json.gz
python -I -B run107.py A/expected.bin B/expected.bin --audit host.json.gz --emit | node --permission --allow-fs-read=.. check107.cjs --audit A/expected.bin B/expected.bin host.json.gz
python -I -B -S route107.py --r106 screen.json.gz
python -I -B run107.py A/expected.bin B/expected.bin --engine ENGINE --cache CACHE --r106 screen.json.gz --device pilot.json.gz
python -I -B run107.py A/expected.bin B/expected.bin --engine ENGINE --cache CACHE --r106 screen.json.gz --pilot pilot.json.gz --device duration.json.gz
python -I -B run107.py A/expected.bin B/expected.bin --r106 screen.json.gz --pilot pilot.json.gz --audit duration.json.gz --emit | node --permission --allow-fs-read=.. check107.cjs --audit A/expected.bin B/expected.bin duration.json.gz pilot.json.gz 106 screen.json.gz
```

同时提供多项时用 `--r101 FILE`、`--r96 FILE`、`--r93 SCREEN MATCHED DRAWN`。含 R96 或 R93 时还需 `--r97 FILE` 一次。Node 端对应使用编号与文件路径，编号不带前缀。只授予本地复算所需目录的读取权限。
