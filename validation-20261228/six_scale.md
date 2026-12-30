# 把稀疏 FP4 的缩放字复制移到长循环之前

**更新选型**　先比较同一布局、同一展开次数的两份 -O3。旧版原样保留，另一份在循环前生成 A 侧缩放字的逐位相同副本。540 份新编译结果均保持原有寄存器数，循环内的 MOV 全部消失，六条独立累加链的间隔也都变成 6。旧版 -O1 留作第二组对照。这是编译结果，尚无新设备成绩。

| 同一个 6 片段任务 | 每线程寄存器 | 主循环每圈 MOV | 累加器间隔 | 核函数 LDG |
|---|---:|---:|---:|---:|
| [原 H](six_h.cu) · -O3 | 62 | 1 | 4 至 8 | 12 |
| [新 H](six_scale_h.cu) · -O3 | 62 | 0 | 6 | 12 |
| [原 V](six_v.cu) · -O3 | 64 | 2 | 3 至 9 | 13 |
| [新 V](six_scale_v.cu) · -O3 | 64 | 0 | 6 | 13 |

表中原版间隔范围取次序 012345、展开 64 次。LDG 计静态指令数，均含 7 条 128 位读取。新旧同布局下的所有 270 对均保持该计数。未测缓存命中、总线流量、周期数或实际驻留。每个线程束的 6 个片段、4,177,920 个 FP32 输出字和每个长任务的 70,093,866,270,720 次稀疏等效运算沿用[六片段布局](six.md)。两种布局下编译器报告的栈、溢出读写均为零。

## 做了哪些改动

- 第一个面板的第二行使用独立的 A 侧缩放字。V 的第二个面板也对第二行做同样处理。B 侧不变。所有加载和写回、两步自检以及完整计算次数都保留。
- 两个相同的 32 位输入执行 `prmt.b32`，选择码 `0x7654` 依次取第二个输入的第 0、1、2、3 字节。每个输出字节与原字对应位置逐位相同，对任意 32 位输入成立。[NVIDIA PTX 手册第 9.7.10.7 节](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#data-movement-and-conversion-instructions-prmt)
- 作为对照，`lop3.b32` 使用同一输入三次，查找表 `0x96` 实现三路异或。只需验证输入位全零和全一两个索引。另保留直接 `mov.b32` 的对照。[NVIDIA PTX 手册第 9.7.9.6 节](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#logic-and-shift-instructions-lop3)

展开 64 次时，主循环每圈有 384 条矩阵指令，共 1,024 圈。新 H 先做 1 次 PRMT，循环内少执行 1,024 次 MOV。新 V 先做 2 次 PRMT，循环内少执行 2,048 次 MOV。实际改变还包括指令调度和寄存器分配，不能按省去的指令数估算 TOPS。间隔是同一累加器两次更新的矩阵指令序号差，含循环回绕。

## 第二种方式核对

1. 对 H 和 V 分别取 90 个规范调用次序、展开 16、32、64 次，共 540 份 PRMT。每一组 90 个次序对应 90 种主循环机器码。另取 012345 的 6 个点分别做 LOP3 和 MOV，总计 552 份编译。
2. 直接 MOV 的 6 份代码段与原版逐字节相同。LOP3 的 6 份仅在循环前的一处或两处指令与配对的 PRMT 不同。将这些已识别的 16 字节指令置零后，代码段逐字节相同。
3. [Python](six_scale.py) 去掉新增定义、恢复每一处缩放输入，结果须与此前冻结源码摘要完全一致。[Node](six_scale.cjs) 从旧版 H 和 V 出发独立生成全部 552 份源码。两种方法分别穷举 65,536 个通用排列选择码和 256 个逻辑表，分别有 16 和 64 种能对相同输入保持恒等。反汇编逐条核对 ELF 字节、分支、循环长度、寄存器、读取与写回。两组测试在完整缓存模式下分别拒绝了 44 和 30 个篡改例。
4. 以上验证只涉及源码、主机编译和可见的指令字段。尚未验证芯片上的隐含寄存器、全部稀疏计算结果或速度。若获准在独占空闲设备试验，先用同样的输入逐字核对输出，再对比完整墙钟和设备时间，优先测 H 的 012345、展开 64 次。不能用最好的短时样本代替连续 1,800 秒的完整验收。

## 复算

公开目录保留[摘要](six_scale.json.gz)、两份 CUDA 示例以及[原许可](six_LICENSE.txt)。不带参数的命令只验证这些公开文件。完整复编译沿用[原有环境和来源检查](six.md)，使用单独的新目录 OUTS，程序只在主机上运行。

```text
python -I -B -S six_scale.py
python -I -B -S test_six_scale.py
node --permission --allow-fs-read=. six_scale.cjs
node --permission --allow-fs-read=. test_six_scale.cjs

python -I -B -S six_scale_build.py BASE TOOLS OUTS
python -I -B -S six_scale.py OUTS BASE
python -I -B -S test_six_scale.py OUTS BASE
node --permission --allow-fs-read=. --allow-fs-read=OUTS six_scale.cjs OUTS
node --permission --allow-fs-read=. --allow-fs-read=OUTS test_six_scale.cjs OUTS
```
