# 驱动与执行说明

## GUI 与驱动分工

默认生成 GUI 上位机。界面负责输入、状态和曲线；一个后台工作线程按计划控制硬件并回传数据。在输入和驱动边界集中校验，工作线程入口统一处理运行异常、finally统一释放资源。为会话所有权和停止保留简单明确的状态，不为假想扩展引入多层服务或复杂恢复框架。界面刷新频率按数据量控制，不能阻塞采集和停止。

## 硬件依据（2026-09-14 核对）

- [NI PXIe-4163 规格](https://download.ni.com/support/manuals/376735b.pdf)：每模块 24 路。本 Skill 不自动使用通道合并；保持 6×24 独立通道身份。
- [NI PXI-2533 规格](https://download.ni.com/support/manuals/374626e.pdf)：1-wire 4×64，256 交叉点。r0–r3 与 c0–c63 均需按实际拓扑确认。
- [NI：PXIe-4163 Pulse Voltage 支持](https://knowledge.ni.com/KnowledgeArticleDetails?id=kA0VU0000000PmP0AU&l=en-US)：不直接套用其他 SMU 的 Pulse Voltage/Pulse Current 功能。阶梯/方波通过支持的 DC/Sequence 功能实现；带宽、边沿及时间误差需实测。

具体 API 签名、枚举、驱动版本及运行状态要求优先查安装的头文件、Python API 文档和 NI 示例；缺项查 NI 官方资料，不猜函数名。限值采用器件、线缆、开关和 SMU 允许值的交集；额定电流、功耗、负载稳定性、接地与共模范围也要核实，不只检查电压设定值。

## NI-DCPower

资源使用完整名称，例如 SMU5/23。从显式库存序号生成顺序，禁止字符串排序把 /10 排到 /2 前面。按 driver 回传 channel 身份映射测量；若 API 只回有序数组，验证该 API 的次序保证和长度，不默认与字典顺序一致。

恒压：DC_VOLTAGE，电压 level 和电流 compliance。
恒流：DC_CURRENT，电流 level 和电压 compliance。
量程、aperture、record length 仅按任务需要配置。建立 session 时防止 reset/默认设置对共享硬件产生意外作用。参数初始化完成后，再遵循该驱动的 commit/initiate/output_enabled 顺序。

单个会话串行调用；独立会话允许并行但要明确谁负责停止与关闭。跨卡严格同步使用明确的共同硬件触发与 arm 顺序，并在目标机验证 skew；不能默默退回 Python 顺序调用。不要假定 PXIe-4163 支持 NI-TClk。若无硬件同步需求，使用简单软件时序，报告允许误差。

采样初始化延时按请求提供；期间不纳入正式记录。已有连续硬件记录必须读出并丢弃暖机样本，正式时间轴归零。使用驱动实际采样间隔，不能用请求值伪造时间戳。

## PXI-2533 两种后端

按用户现有配置二选一，不默认实现两套。

- **NI Switch Executive**：保持用户指定虚拟设备名。先展开命名状态为物理端点并与计划比对，再连接；读取完整会话连接集确认无额外连接。多个虚拟设备之间也要检查共享物理模块和硬接线，不能分开判安全。
- **直接 NI-SWITCH**：在没有 NI-SE 配置且任务需要时，按模块分别打开 session，使用已核实的 2533 拓扑及端点字符串。若驱动无法提供完整状态读回，明确监测边界，不把软件缓存标为实测连接。

计划中 routes 是物理交叉点的完整目标集合。NI-SE 的状态名与计划别名可以不同，适配器必须显式映射，不能假定自定义名称已经存在于 MAX。

旧目标机 64 位 NI-SE 曾报 -29002，而 32 位 LabVIEW 正常：用实际位数/DLL版本/同名设备 open-close 验证是否复现。只有复现时才沿用 32 位 Windows PowerShell 桥接，不默认要求所有环境桥接。桥接按小批/单状态验证，带超时及请求 ID；通信失效停止输出流程。会话打开本身未必对所有驱动都完全无副作用，未核对初始化语义不要称其只读。

## 抽象执行轨迹的含义

validate_program.py 的 --trace 不包含可直接运行的 NI 调用。它用于审查生成程序的动作顺序：

configure_disabled → 每次路由变化时 quiesce / disconnect_owned / connect / wait_settle / verify_routes → apply / hold_measure → cleanup。

quiesce 是“撤除激励、确认安全电压、适当关闭输出”的适配器操作；失败后不可继续。apply 才按程序要求启用输出。直接接线和保持同一路由无需 Connect。额外连接的验证必须早于任何非零输出。所有中途失败都转 cleanup。
