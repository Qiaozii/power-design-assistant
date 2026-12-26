# 资料来源与开源项目学习笔记

## 按问题找证据

- [板级应用与厂商计算示例](board-designs.md) 包括可复算的 BD01、BD06、BD09、BD11。按表号和公式核对输入、电流、ESR 及热条件。
- [固定提交的 GitHub 案例](github-hardware.md) 提供硬件文件和作者声明。GH21 是受厂商条款约束的固件，GH22 是仿真。
- [工业与高压设计](industry.md) 区分原厂测试、产品规格与迁移风险。
- [场景排查](application-review.md) 适合 USB、电池、跨压、热插拔和多轨复位。

案例核对日期为 2026-12-25。每个案例用独立的三级标题、唯一编号和三行项目符号（依据、迁移、原文）。新增时沿用同类条目格式，链接写为 Markdown，GitHub 使用完整提交号。仅有确定直流工况时才更新 cases.py 的 DC 索引，运行测试并核对原文可访问性。

## 历史资料线索

以下为原仓库保留的学习笔记，未逐项重新验证。项目标题、工具默认值和社区经验均不能当作器件保证值。正式计算以对应原始资料和当前脚本的模型说明为准。

## 官方 Agent Skills 与写作参考（方法论）

| 项目 | 学到的要点 |
|---|---|
| [anthropics/skills](https://github.com/anthropics/skills) | SKILL.md 结构（YAML frontmatter `name`/`description` + 指令正文）、`template/SKILL.md`、渐进式披露、`skill-creator` 元技能、脚本/参考/资产三层组织 |
| [paladini/how-to-create-a-skill-tutorial](https://github.com/paladini/how-to-create-a-skill-tutorial) | description 触发词工程、token 预算、`references/` 一层深链接、确定性脚本的退出码协议、测试与 evals |
| [agentskills/agentskills](https://github.com/agentskills/agentskills) | Agent Skills 开放规范：Discovery → Activation → Execution 三级加载模型、目录结构 |

## 电源设计计算器与工具箱

| 项目 | 学到的要点 |
|---|---|
| [satishgaurav/powerstage](https://github.com/satishgaurav/powerstage) | buck/boost/IBB 稳态公式（占空比、纹波、RMS、DCM 临界）、损耗分解（导通/开关/栅极/Iq/DCR）、RDS(on) 温度线性化与电热迭代、PCM 环路模型（Ridley 简化：k、ωp、ω_rhp）、Type II 综合公式、Bode/PM/GM 计算、闭环输出阻抗与负载阶跃（FFT）、设计检查状态分级（ok/warn/bad）、Monte Carlo/what-if |
| [mehdi-belhaj-eea/hardware-design-kit](https://github.com/mehdi-belhaj-eea/hardware-design-kit) | 预充/反接/TVS 浪涌/ESD/hold-up 公式、DM/CM EMI 滤波器设计与阻尼（Middlebrook 判据、最优 R_d/C_d）、flyback 变换器与变压器（匝比、气隙含边缘磁通、iGSE 磁芯损耗、Dowell 交流电阻、McLyman 温升）、测量链误差预算、IPC-2221 走线/过孔、IEC 60664-1 爬电/间隙/海拔修正 |
| [srinikethpr/buck-converter](https://github.com/srinikethpr/buck-converter) | 电压模式 buck 的 LC 谐振 f0、Q/Qmax、ESR 修正、PWM 增益（Vin/Vramp）、Type III 补偿与相位裕度对比思路 |
| [fangteng0505/buck-design-lab](https://github.com/fangteng0505/buck-design-lab) | 离线/零依赖设计计算器的工程取舍、CCM/DCM 边界（I_crit=ΔI/2）、纹波分解（电容项 + ESR 项）、CSV 导出、模型假设披露 |
| [nightswimmer/TPS54360B-Calculator](https://github.com/nightswimmer/TPS54360B-Calculator) | 按 datasheet 方程逐项选型（RT、反馈分压、电感、输入/输出电容、Type 2A 补偿、损耗/效率、E24/E96 查表、设计 JSON 保存/覆盖、公式可追溯展示） |
| [hamedsargoli/Flyback-Designer](https://github.com/hamedsargoli/Flyback-Designer) | flyback 三模式（AC-DC、DC-DC、充电器）、CCM/DCM 自动判定与边界复核、匝数/气隙/窗口填充/磁芯库、RCD 钳位、MOSFET 损耗与 70%/85% 电压电流应力校验、集肤深度与利兹线提示、公式逐步展示 |
| [wcyb/MC34063A_CompCalc](https://github.com/wcyb/MC34063A_CompCalc) | 经典 MC34063A 开关电源元件计算器（入门案例） |
| [ethz-pes/AI-mag](https://github.com/ethz-pes/AI-mag) | 功率电感 FEM+ANN 建模与多目标优化（Pareto 前沿），电感设计流程与损耗/热指标提取 |

## 电源树、拓扑与仿真框架

| 项目 | 学到的要点 |
|---|---|
| [smariel/PTree](https://github.com/smariel/PTree) | 电源树建模（源-级-负载连接）、各电源轨消耗清单、图形化汇总 |
| [kosokno/LTspicePowerSim](https://github.com/kosokno/LTspicePowerSim) | 基于 LTspice 的电源电子仿真环境：Type II FRA、PCM buck/boost、CC/CV 充电、BCM flyback、PSFB、LLC、totem-pole PFC 示例与收敛优化模型 |
| [lonaparte/PESLite](https://github.com/lonaparte/PESLite) | Python 电源变换器多速率时域仿真器；作为 LLM 推理/校验的确定性后端思路；开关模型 vs 平均模型、事件边界 |
| [mohammadrezwankhan/matlab-simulink-energy-lab](https://github.com/mohammadrezwankhan/matlab-simulink-energy-lab) | 电池 RC 模型、热模型、变换器与 BESS 控制的可复现示例与验证证据 |
| [opensourceelectrical/simulating-magnetics-for-power-electronics](https://github.com/opensourceelectrical/simulating-magnetics-for-power-electronics) | 《Modelling and simulation of magnetics for power electronics using Python》配套仿真 |
| [dcWiemann/pecanet](https://github.com/dcWiemann/pecanet) | Python 电源电子、控制与电气网络建模仿真框架 |
| [XicuM/PowerLab](https://github.com/XicuM/PowerLab) | Python 电源电子与电气系统仿真库 |
| [microchip-pic-avr-solutions](https://github.com/microchip-pic-avr-solutions)（epc9148/epc9143/epc9151/epc9153） | 数字电源参考设计固件：三电平 buck ACMC、Type IV 电压模、双向 buck-boost 控制方案（了解数字控制与参考设计组织） |

## 电源完整性 / PDN / 去耦

| 项目 | 学到的要点 |
|---|---|
| [gerhardmalberg/pcb-pi-lab](https://github.com/gerhardmalberg/pcb-pi-lab) | KiCad 几何 + Gmsh + Elmer + ngspice：DC PDN 压降/电流分布/铜损、AC PDN 驱动点与转移阻抗/谐振/去耦比较/目标阻抗检查、有限上升时间负载瞬态（Droop/过冲/建立时间）、稳态电热耦合迭代 |
| [harsh-hw-dev/Power-Distribution-Network-Analyzer-using-Altium](https://github.com/harsh-hw-dev/Power-Distribution-Network-Analyzer-using-Altium) | PDN 压降/电流分布/目标阻抗与电容放置的入门案例（12 V 三负载仿真流程） |
| [mehdi-belhaj-eea/hardware-design-kit](https://github.com/mehdi-belhaj-eea/hardware-design-kit) | hold-up 储能、ESR/热耦合、PCB 平面电阻；为 PDN 分析提供基础公式 |

## 器件/硬件参考设计（用于了解工程实践与案例格式）

| 项目 | 备注 |
|---|---|
| [Rootthecause/DCDC](https://github.com/Rootthecause/DCDC) | 600 V→24 V 开源 DC/DC 变换器（信用卡尺寸），含设计文档 |
| [AzidoPP/HVCCPS](https://github.com/AzidoPP/HVCCPS) | 2200 V / 200 mA / 400 W 高压电源 |
| [M4a1x/TPS5430](https://github.com/M4a1x/TPS5430) | TPS5430 buck 模块（JLCPCB 器件） |
| [gemesa/stm32-dc-dc](https://github.com/gemesa/stm32-dc-dc) | STM32 数字控制 DC-DC 变换器 |
| [PranayJagtap06/DC-DC-Converter](https://github.com/PranayJagtap06/DC-DC-Converter) | 计算临界电感/滤波电容的 Python 计算器 |
| [k-okoli/variable-smps-project](https://github.com/k-okoli/variable-smps-project) | 15 V/3 A 恒压恒流（CV/CC）台式可调电源设计 |
| [LeChuangDev/LeChuangDev](https://github.com/LeChuangDev/LeChuangDev) / [fireswings/Ohmage](https://github.com/fireswings/Ohmage) | 中文硬件电源拓扑/测量与离线电路参数计算器（开关电源功率级参数、幅频曲线、E24 偏差提示） |
| [microchip-pic-avr-solutions](https://github.com/microchip-pic-avr-solutions) | 工业界数字电源参考设计固件的组织方式与控制方案披露 |

## 标准与公开资料（供进一步查证；具体条款以标准最新版为准）

- IPC-2221：印制板载流（走线宽度/温度上升）经验公式
- IEC 60664-1：绝缘配合（电气间隙、爬电距离、海拔修正）
- IEC 61000-4-2 / IEC 61000-4-5 / DO-160G Section 22：ESD 与浪涌/针注波形与等级
- CISPR 32（EN 55032）：多媒体设备发射限值（Class B 参考值）
- TI 应用笔记：降压变换器功率级计算（如 SLVA477 系列）、Type II/III 补偿与电流模式小信号模型、TPS54360B/TPS55340/TPS7H4003 等 datasheet 中的设计方程
- Erickson & Maksimović《Fundamentals of Power Electronics》：输入滤波器阻尼与 Middlebrook 判据、DCM/CCM 与磁件基础
- McLyman / iGSE：磁芯损耗与温升经验公式

> 说明：以上多数项目为个人/社区开源项目，部分为教学性质。本技能只提炼可复用的方法与公式，具体器件的选型与参数必须以厂商 datasheet 与官方设计工具最终核实。
