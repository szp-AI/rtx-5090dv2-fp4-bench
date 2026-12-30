# R93　对八片段短测第一名做两次独立确认

**主机预检与合成记录测试，不含设备测速结果。** [R91](../r91) 给出了仅利用前四次程序顺序就能使等速程序看似更快的反例。因此 [R83](../r83) 的短测只能提名候选。本目录把已固定的两套复测程序与新输入、计时及先后关系绑定起来。

## 只复测第一名

[R97](../r97) 数值验证与 R83 的 24 个比较位置先要逐项匹配。对通过 R83 全部筛选的组合，按两种对照与三种计时下最小的吞吐比排名。数值相等时依次选完整计算墙钟较短的组合、固定程序表中靠前的程序、较少的每块线程数。没有候选就结束，不能跳到复测阶段。

每个阶段有九套输入，包含一次短循环布局、两次正式循环暖机、六次正式输入。加上 R83，共 27 套输入，其种子、输入对摘要和预期输出摘要都各不相同。复测每阶段包含 72 次布局与暖机、2,592 次计时，合计 2,664 次提交和 11,129,978,880 个输出字。程序在每次提交后检查所有结果位与保护区，结束时再核对设备中的输入。没有计入连续吞吐成绩。

| 阶段 | 对照 | 通过条件 |
|---|---|---|
| matched | 每行三组，前 23 次程序相同，最后一次分别用第一名与两种对照 | 至少五个共同输入上，三种计时、两种对照的校正优势都至少 650 µs，去掉任意一行或两行后仍为正 |
| drawn | 前八次结束并核对结果后，独立等概率选择第九次的程序 | 对每种对照和计时，方向命中至少 95 / 144，平局不给分 |

第一阶段必须先通过。第二阶段采用 [R92](../r92) 的规则，前八次的均值用作预测基准。每次抽签前后打点并与两侧提交的先后关系核对。在首次抽签前落盘记录已使用的组合，抽取后中断不重试。95 / 144 的条件概率界依赖每次选择公平、独立、无法提前获知等假设。记录无法证明抽取过程符合这些假设，也不能单凭统计检验确定提速原因。

电量一致性、时间覆盖、计数与客户端核对按原程序执行。每个复测记录包含原始提名记录的摘要，第二阶段还包含第一阶段摘要。[核对程序](link93.py) 比较从初测到两次复测共 72 个驻留容量读数与数值验证记录。任何一次错配都拒绝。得到长测资格只表示值得另做连续实测。

## 无设备核对

在保留相邻目录的仓库根目录执行。流程检验只在内存中生成时间线，输出带有测试标志。Python 独立检验输入、计时、次序和先后约束，Node.js 重新构造次序，复算每阶段得分与容量表。

```sh
python -I -B -S r93/plan93.py
node r93/host93.cjs
python -I -B -S r93/test93.py
python -I -B -S r93/test93.py --meter-test | node r93/check93.cjs --meter-test
python -I -B -S r93/test93.py --pipe | node r93/check93.cjs --pipe
python -I -B -S r93/testlink93.py
python -I -B -S r93/testlink93.py --pipe | node r93/link93.cjs --pipe
```

## 采集和复算

保持 R83 的环境与独占条件，功耗上限 400 W。下列第一条仅做主机预检，也可改用 drawn 做主机预检。后两次设备采集均以此前全部检查通过为前提，各用新文件。最后一行仅复算已有记录。

```sh
python -I -B r93/guard93.py TOOLCHAIN REFERENCE matched --host
python -I -B r93/guard93.py TOOLCHAIN REFERENCE matched --proof proof97.json.gz --screen screen83.json.gz --device matched.json.gz
python -I -B r93/guard93.py TOOLCHAIN REFERENCE drawn --proof proof97.json.gz --screen screen83.json.gz --matched matched.json.gz --device drawn.json.gz
python -I -B -S r93/link93.py proof97.json.gz screen83.json.gz matched.json.gz drawn.json.gz | node r93/link93.cjs proof97.json.gz screen83.json.gz matched.json.gz drawn.json.gz
```
