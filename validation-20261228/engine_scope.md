# 确认负载读数来自哪张卡

有两个现象会让单卡空闲判定出错。实测 Windows 同时列出了多条厂商、产品和子系统编号相同的适配器记录。两种方法选出的目标卡一致。两组采集中，该卡所有有效引擎名称都没有包含 Compute 或 CUDA。正在运行的矿工却在该卡的 3D 引擎上频繁超过负载门限。其他适配器有 Compute 类名称。

**保留对全部引擎、全机进程、功率、温度和其他运行条件的检查。** 同卡核对只能增加拒绝条件。引擎名称不能单独证明空闲，也不能用来推断算子或指令类型。多个 Windows 条目不能证明存在多张相同的物理显卡。

## 两次只读观察

| 分开采集的组数 | 有目标卡及其他适配器 | 目标卡无 Compute 或 CUDA 标签 | 其他适配器有此类标签 | 矿工在目标卡同一 3D 引擎读数至少 35% |
|---|---:|---:|---:|---:|
| 120 组双查询 | 120 | 120 | 120 | 119 |
| 12 组 PowerShell 查询 | 12 | 12 | 12 | 11 |

双查询在每组内要求两路都满足条件。高负载要求同一个进程、适配器、物理节点、引擎和类型在两路分别达到门限。119 次相邻组比较全都有延续的目标行。第二次走独立程序路径，另取一段样本。两条路都读 Windows 性能计数器，它们共享底层数据源。每组按是否命中计一次。表中的 35% 是某个引擎触及现有防争用门限，不能把其余组判成空闲，也不能把多引擎百分比之和当作整卡利用率。

1. [单卡核对](card_scope.py)在当前 Windows 用户范围内保存一份经 DPAPI 保护的随机密钥和设备标记。每次单独读取 NVML，单卡身份不符即拒绝。仅在调用者已拥有 CUDA 上下文时可另做 CUDA UUID、LUID 及节点核对。本次没有创建或读取 CUDA 上下文。
2. [第一条路径](adapter_match.py)将 NVML 的 PCI 总线、设备号、功能号及厂商产品号匹配至 WDDM 枚举，要求唯一单节点命中。[查询](engine_scope.py)先校验实例名、状态和取值，再比较目标卡的实际行集合。无效值、重名、未知适配器和没有公共行均不接受。名称结构按本机观测解析，系统格式变化时应重新确认。
3. [第二条路径](dxgi_check.ps1)经 nvidia-smi 和 .NET 独立核对本机标记。从即插即用设备的总线和地址选中设备接口，用显示接口名称打开适配器，与 DXGI 的标识和厂商信息相交，再用 Get-Counter 读取。仅凭厂商、产品和子系统号选卡时出现多解。[交叉复核](adapter_link.py)通过内存管道对照两条路径的适配器标识。
4. 旧的双查询计数若为 (1,1,2)，表示每路各有一行且合并后有两行。这两行可以互不重叠。保留全部引擎的限载逻辑仍会拦下单行 98% 的负载，但计数本身无法证明共同看见目标卡。本次的附加校验要求两路有共同目标行，连续观察还要求相邻两组之间存在公共目标行。它不改写以往成绩。

## 可复核范围

[公开汇总](engine_scope.json)没有原始实例、用户时序、密钥、标识和本机保护文件。[Python 测试](scope_verify.py)与 [JavaScript 复算](scope_check.cjs)在三行目标、一行其他的合成集合上逐一检查 225 对非空组合，148 对有公共目标行，77 对没有。另测错卡、错误节点、无效数值、行名混淆与断开后重连。两套离线程序复核规则和汇总关系。它们不能在第三方机器上证明历史硬件身份。该检查也不能追溯补齐旧成绩的数据。

```text
python -I -B -S scope_verify.py
node scope_check.cjs
```

实际观察仅限已授权的 64 位 Windows 同卡环境，涉及已有的矿工进程、英文性能计数器和本机保护文件。用 card_scope.py 的 --enroll 参数创建一次本机记录，--verify 校验。engine_scope.py 的 --observe 和 dxgi_check.ps1 的 -Anchor 都需要该文件。-CompareOnly 只核对两种选卡结果。不要将本机记录写入仓库。关联结果只表示指定读取时刻的设备身份，不能证明两次读取之间绝无设备变化。

## 依据

- Microsoft 说明多引擎调度、利用率汇总和 API 的关系。[GPU 引擎说明](https://devblogs.microsoft.com/directx/gpus-in-the-task-manager/)
- 单次函数调用成功后也须逐个检查计数器状态。[PDH 状态](https://learn.microsoft.com/en-us/windows/win32/perfctrs/checking-pdh-interface-return-values) · [PDH 数组](https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhgetformattedcounterarrayw)
- Windows 提供显示适配器接口、名称查询和本机唯一标识。[接口类](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/guid-display-device-arrival) · [名称查询](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/d3dkmthk/ns-d3dkmthk-_d3dkmt_openadapterfromdevicename) · [DXGI](https://learn.microsoft.com/en-us/windows/win32/api/dxgi/ns-dxgi-dxgi_adapter_desc1) · [Windows SDK](https://raw.githubusercontent.com/microsoft/win32metadata/main/generation/WinSDK/RecompiledIdlHeaders/shared/d3dkmthk.h)
- 设备和用户范围的接口文档。[NVML](https://docs.nvidia.com/deploy/nvml-api/latest/api/group__nvmlDeviceQueries.html) · [CUDA 驱动 API](https://docs.nvidia.com/cuda/cuda-driver-api/group__CUDA__DEVICE.html) · [Windows 数据保护](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata)
