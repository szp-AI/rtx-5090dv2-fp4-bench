# 同条件标准版 RTX 5090 对照协议

**状态　尚无通过核对的标准版硬件计数文件。** 本机只有一张 RTX 5090 D v2。仓库提供相同计算镜像、采集方法、D v2 参考记录和离线核对程序。自检结果来自现有 D v2 档案，没有模拟标准版数据。

[分时计数报告](K780-PM.md) · [前序负载与跨启动测试](K780-HISTORY.md) · [标准版采集和比较程序](k780_peer.py)

## 公开参考与缺口

[标准版 5090 的公开 PRL 记录](https://oc.peakminer.org/profiles/pearlhash/rtx-5090/bc19c191-31cf-4987-ab52-b5ba73fd6fad)列出 400 W 和 399.8 TH/s，矿工版本为 2.22.3。页面没有同一测试镜像的 CUPTI 原始分时计数。该记录适合说明矿速量级，不能用来计算两张卡的 Tensor 指令速率差。

本次检索还查看了 [GB202 计算验证](https://github.com/waynehacking8/blackwell-tensorcore-kernels/blob/main/VALIDATION.md)、[消费卡 FP4 测试](https://huggingface.co/datasets/witcheer/rtx-5090-benchmarks/blob/main/reports/fp4-consumer-blackwell.md)和 [Accel-Sim](https://github.com/accel-sim/accel-sim-framework)。没有从所查页面取得匹配下列条件的记录。这不排除有未公开或未检索到的样本。

## 接受条件

- [NVIDIA 型号表](https://download.nvidia.com/XFree86/Linux-x86_64/595.84/README/supportedchips.html)列出标准版 2B85、D v2 2B8C 和 D 2B87。采集程序要求单张标准版 5090、Windows WDDM、既有功耗上限 400 W，采集前后检查型号和驱动。与 D v2 的 595.79 不同的驱动会被明确标记，只供探索性比较。
- 保持相同的 170 个 SM、七个计算镜像、输入摘要、CUPTI 13.3.35、计数组合、启动次序和采样周期。运行时停止其他 GPU 计算，保留相近的桌面环境。不要为本测试变更系统安全设置。需要已具备本机计数器访问权限。[NVIDIA 的版本支持说明](https://developer.nvidia.com/ERR_NVGPU)与 [PM Sampling 文档](https://docs.nvidia.com/cupti/13.3.1/api/group__CUPTI__PM__SAMPLING__API.html)。
- [CPU 复算](k780_pm_audit.py)检查每次输出记录布局、SM 位置、指令总数和时间格完整性。严格使用现有参考数据的首格处理方式。其他时间戳格式要独立审核，不能修改计数来通过核对。元数据可人工编辑，程序不能证明第三方数据来源真实。
- 先比较每个活跃 SM 周期的指令数和同一启动内的变化，再看频率、标量与 FP32 累加对照。若标准版重复出现近似降幅，应首先检查共同的计时和调度因素。若仅 D v2 反复出现，才会加强型号相关解释。单一对照仍难以分离驱动、固件和芯片机制。

## 使用方式

下列只读检查无需启动 GPU 测试。`--self-test` 使用 Python 和 NumPy 回放 D v2 归档，并检查是否拒绝 D v2 冒充标准版、错误功耗、输入摘要不一致、采样周期变化、区间缺失和溢出记录。

```text
python -I -S -B k780_peer.py --identity
python -B k780_peer.py --self-test
```

按 [K780-PM 的准备步骤](K780-PM.md)准备 TOOLS 目录。使用仓库的原始 LF 文件，采集前核对脚本 SHA-256。`--collect` 是下面唯一会启动 GPU 计算的步骤。它运行[同一采集脚本](k780_pm_bounded.py)，在本地生成原始数据和单独的配置记录。程序不设置功耗、时钟和访问权限，不控制矿工，不上传数据。

```text
python -I -S -B k780_peer.py --collect TOOLS local-capture.json.gz
python -B k780_peer.py --prepare local-capture.json.gz peer-relative.json.gz
python -B k780_peer.py --compare peer-relative.json.gz
```

若自愿贡献结果，先审核生成的相对时间文件。可在本仓库提交仅含该数据和实验条件的 Pull Request。不要提交原始异常时间戳、设备序列号、矿池账号、驱动 DLL 或编译后的程序。采样覆盖整卡，可能包含同期桌面活动。分析第三方结果请使用本仓库的代码，只把对方的归档作为数据输入。

本机已运行身份查询、D v2 回放和拒绝测试。标准版实机采集、清洗及双卡比较尚未验证。
