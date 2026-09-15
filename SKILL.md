---
name: ni-pxie-safe-programming
description: Build and verify concise Python GUI control applications for six NI PXIe-4163 SMUs (144 channels) and configurable PXI-2533 matrices. Use for channel configuration, source/measure sequences, matrix routing, live measurements, NI driver integration, and existing control application fixes.
metadata:
  version: "2.1"
---

# NI PXIe 可配置编程

为 6 台 PXIe-4163（各 24 通道，总计 144）及任意数量 PXI-2533 生成精简、可验证的 Python GUI 上位机。任意编程指可组合的通道、连接、源测步骤和时序，实际范围受接线、驱动、器件额定值约束。

## 先明确资源，再生成代码

- 盘点 6 台设备的实际 NI MAX 名称，每台使用 0–23；可选择 1–144 路。不能继续把 SMU5 截断为 8 或 12 路，也不能固定预留 SMU5/8–11。
- 每台 PXI-2533 是单线 4×64 矩阵：r0–r3、c0–c63，256 个交叉点。开关数量、物理名称和虚拟设备名来自项目配置。
- 区分物理模块、外部接线、NI-SE 路由名、DUT 端点和 SMU 通道。多模块之间只有实际导线产生连接；不自动假设公共 R1、公共地或矩阵拼接。
- 从已有代码/配置读取能够确定的参数。缺少实际接线时可生成明确标注的离线示例；不得把示例映射当作已确认硬件。
- 已授权的软件修改、离线验证直接完成。真机操作遵循已明确的授权范围；只在缺少会影响实际输出的关键参数或要超出授权时询问，勿反复确认同一操作。

## GUI 是默认交付形式

新建控制程序默认提供可运行的 GUI 上位机，不能用配置文件和命令行脚本替代，除非用户明确要求纯脚本。现有 GUI 优先沿用原框架；新项目优先使用本项目已采用的 PySide6，实时曲线按需使用 pyqtgraph。局部修复只处理请求范围。

界面围绕实际操作：设备/通道和矩阵路由选择、源测与时序参数、连接/开始/停止、运行状态和实际 V/I。按任务提供实时曲线、步骤编辑或表格导入；保留已有且用户需要的功能，包括144路显示、参数保存及可隐藏面板。控件可缩放，采集期间界面保持响应，停止按钮可用。

GUI 通过后台工作线程执行阻塞的 NI 调用，使用信号回传数据；运行时不能重复启动或竞争同一硬件会话。简单任务只需窗口、工作线程/执行器、必要的驱动适配与配置，不强制多层架构。数据库、后台服务、插件系统、多格式导出和 EXE 打包只在任务需要时增加。

## 避免过度防御性编程

- 在用户输入、配置导入和驱动返回边界集中验证一次；对已经验证的内部参数使用明确约定，不在每个函数重复检查类型、范围与空值。硬件路由实际变化后的回读仍需执行。
- 只处理可以明确应对的错误。在工作线程/硬件生命周期出口集中捕获并清理，必要的逐资源 cleanup 除外；不在每层包裹宽泛 try/except，不静默吞错或用默认值掩盖失败。
- 连接失败清楚报错并允许用户重试，不叠加自动重连、无限重试、多套 fallback、复杂健康监控；只有已证明必要的兼容方案才加入。
- 不为每一步输出弹出确认框，不反复要求批准已授权的流程。错误信息给出具体设备/通道、原因和可操作提示，避免重复弹窗。
- 保留会影响硬件和结果正确性的保护：限流/限压、连接冲突检查、切换顺序、超时、停止和统一资源清理。不要为了缩短代码删除这些必要逻辑。

## 配置与离线校验

编程前阅读 [通用配置合同](references/program-contract.md)。新增任务采用 v2 合同，不受 t0–t127、t999 或 384 行限制：

```powershell
python scripts/validate_program.py references/program-example.json
python scripts/validate_program.py references/program-example.json --trace
```

示例包含全部 144 路库存、3 台示例矩阵、跨模块接线及电压/电流源步骤。执行这两条命令只检查 JSON，并输出抽象执行顺序；不加载 NI、不执行硬件动作。

校验器检查所有资源、端点、步骤、完整设定值、量纲与限值，并对每步合并后的路由和硬接线做连通性检查，阻止输出源直连冲突。配置中的 DUT 电路、额定值及未记录导线仍须人工/实机核实。

## 生成程序必须满足

1. 运行前验证完整计划，固定资源和通道顺序；执行同一份已验证的不可变计划。GUI 线程不直接控制会话。
2. 为本任务使用的资源建立唯一所有者。没有使用的通道不创建输出任务；部分初始化失败也关闭已创建资源。
3. 配置零初值、源模式、合适的量程和电流/电压限制，再按所用驱动状态机启用/启动输出。禁止照抄其他模块专用 API。
4. 路由改变前使相关源进入已确认的无激励状态；先断旧连接，再接新连接，等待稳定、回读确认完整目标连接，随后输出。仅 Connect 成功或 IsConnected 为真不足以排除额外连接。
5. 原路由不变时不重复开关。直接接线任务允许空路由；单独连接开关不附带 SMU 输出。等待支持停止。
6. 每步读取实际 V/I、通道身份、时间、compliance。恒压检查限流；恒流检查限压。绝不把无效测量填 0 或把设定值称为实测值。
7. 正常结束、停止、超时、compliance、异常均进入清理；不隐瞒清零失败。见 [安全退出](references/safety-boundary.md)。
8. 使用 [驱动与执行说明](references/ni-python-workflow.md) 实现 NI 后端，使用 [准确性验收](references/validation-and-delivery.md) 验证。离线通过只证明已检查的软件条件，不能保证实际接线或仪器精度。

## 旧工程兼容（仅按需）

仅用户要求维护旧 128/132 路工程时，读取 [旧接线](references/pxie4163-128x128-profile.md)、[旧配置](references/pxie4163-128x128-profile.json) 和 [旧 Excel 合同](references/workbook-contract.md)，使用原 validate_hardware_profile.py / validate_voltage_program.py。旧默认限值、状态名和通道角色不继承到新任务。

scripts/audit_ni_python_project.py 是可选的文本导航工具；关键词命中率不是程序准确性的验收依据。
