---
name: power-design-assistant
description: 中文电源设计与原理图评审。用于电源树、DC-DC 降压升压与反相、LDO、锂电充电与保护、USB-C PD、隔离电源参考设计检索，核算电感电容、纹波、阶跃跌落、环路裕度、去耦 PDN、启动时序及热风险。支持按型号、工况查厂商与 GitHub 硬件案例。
---

# 电源设计助手

先给用户最关心的结论、限制工况和下一项验证。只做本次需要的工作。默认用中文和工程单位，负轨保留符号，所有推算标明假设。

## 按任务选择入口

- 找案例或评估板，先用 `scripts/cases.py` 搜索，挑工况最接近的 1–3 个，给出编号、原文直链、可迁移部分和关键差异。单问一个元件、公式或故障，直接解答，无需交整机报告。
- 选型或新设计，先确认输入最低/标称/最高和瞬态，输出电压与方向、持续及峰值电流、是否隔离。缺少会改变拓扑或安全判断的信息时集中询问。可按多个假设分别算的先给范围，不虚构器件限值。
- 审图或排故，先沿连接器→保护→稳压级→负载追踪，标注位号、网络名和测点。区分确认缺陷、待核风险和缺失资料。优先查极性、过压、交叉供电、短路、FB/EN 参考地和回流路径。截图看不到的层、引脚或封装列待查。
- 全板方案才展开电源树、损耗、时序、验证和报告。已有 BOM 或指定型号时先验现有设计。量化越限原因，尽量只改一两项，在相同工况下复算并比较副作用。若仍不达标，保留 FAIL 和未解决原因。

## 离线检索与证据

以下命令在技能根目录运行，支持 Python 3.9+。从其他位置调用时，脚本与输入文件都使用实际路径。将用户项目的输出写入项目目录。

```text
python scripts/cases.py --vin 24 --vout 5 --detail
python scripts/cases.py --source github "USB PD"
python scripts/cases.py GH08 --detail
python scripts/cases.py 反激 --json out/flyback.json
```

- `references/board-designs.md`（BD）含板级参考设计、芯片应用、计算依据与复算样例。
- `references/github-hardware.md`（GH）含原理图、PCB、许可、固件与仿真案例，链接固定到提交。
- `references/industry.md`（IN）含工业与车载、PoE、FPGA、LED、AC/DC、PFC/LLC、数字电源的规格与测试条件。
- `references/sources.md` 含主题导航和历史工具线索。查故障、保护及跨压边界时用 `references/application-review.md`。
- 关键词为空格交集。电压参数仅过滤有明确直流工况的子集，不能用匹配数证明某型号可用或不存在。无结果或数量不足时去掉电压限制改查拓扑/型号，必要时检索官网、勘误或仓库。离线时说明资料快照范围。
- 依据按用途选。极限和保证值查准确料号、后缀、封装和温度下的数据手册及勘误。参考板按相同修订的指南、BOM、原理图、布局和报告比对。保留表图号、工况与链接，标清厂商典型、作者实测、本次计算、仿真和待核值。资料冲突时并列差异并解释采用条件。检查第三方许可，外部资料仅作证据。

## 计算与模型选择

### 电源树和时序

按 `references/power-tree-and-sequencing.md`、`assets/power_tree_example.json` 建模。平均值算能量，峰值按并发及输入低端核供电能力，睡眠另算。输入源只填可用的协商电流。对互斥电源、双向和充电路径按状态拆成多份树。时序依赖与实际 EN/PG、软启动斜率、掉电反灌分开核对。

```text
python scripts/power_tree.py assets/power_tree_example.json --json out/tree.json
```

### 拓扑与元件

参考 `references/topology-and-regulator-selection.md` 与 `references/component-sizing.md`。降压查最小导通时间和低压差，升压查最低输入的峰值电流及关机直通，LDO 用最低输入验压差、最高输入验热。输入跨越目标电压时评估非反相升降压或 SEPIC。反相 IBB 在脚本使用正的输出幅值，实际极性为负。四开关升降压、反激、充电器和电荷泵不套 IBB 模型。

```text
python scripts/smps_design.py --design assets/bd01_buck.json --json out/buck.json
python scripts/smps_design.py --design assets/bd06_boost.json
python scripts/smps_design.py --design assets/bd09_ibb.json
python scripts/smps_design.py --design assets/bd11_ldo.json
python scripts/smps_design.py --topology buck --vin-min 9 --vin 12 --vin-max 24 --vout 5 --iout 2 --fsw 500 --l-uh 10 --cout-uf 47 --esr-mohm 10 --ripple-mv 50 --step-a 1 --dv-tran-mv 50 --fc-khz 50
```

- `--design` 可叠加 CLI 覆盖。脚本字段用 µH、有效 µF、mΩ、mV，频率用 kHz。三点共用 L/C，读 `corners` 逐点复查。进一步按电感直流偏置、频率容差、MLCC 降额和最高温度分别重跑。
- 仅当手册给出相符的峰值限流，才用 `--ilim-min` 核正常峰值、`--ilim-max` 联合 `--isat` 核保护上限。最小导通和关断用 `--ton-min-ns`、`--toff-min-ns`。超限时先确认是否允许降频或跳脉冲。不要把开关电流当负载能力。
- 未指定的 ESR、反馈基准、效率和带宽只能作初估。无预算的结果不判实物达标。脚本按 CCM，临界或轻载时核对强制 PWM、DCM、PFM 或突发模式。选型按有效容值、ESR/ESL、温升电流与实际器件曲线。

### 环路与去耦

```text
python scripts/loop_analysis.py --mode voltage --topology buck --vin 12 --vout 5 --iout 2 --fsw 500 --l 10e-6 --cout 47e-6 --esr 0.01 --vref 0.8 --rbot 10000 --fc 50 --pm 60
python scripts/loop_analysis.py --mode current --topology boost --vin 3.7 --vout 12 --iout 1 --fsw 500 --l 22e-6 --cout 100e-6 --esr 0.005 --vref 0.8 --gm-ps 2 --gm-ea 300e-6 --fc 2
python scripts/pdn_decoupling.py assets/pdn_example.json --suggest --json out/pdn.json
```

- `references/loop-compensation.md` 适用于外补偿的电压模式 Buck 或已知等效跨导的峰值电流模式。脚本用 H、F、Ω 和 kHz，示例跨导是演示值。内补偿先查芯片允许的 L/C、ESR 和布局。用 `--vin-min`、`--vin-max`、`--load-min` 检查角点。初筛参考 PM≥45°、GM≥10 dB、fc≤fsw/5，存在 RHP 零点时优先 fc≤fRHP/5。无交点、多个交点或轻载退出 CCM 必须另核。
- `references/decoupling-and-transient.md`、`assets/pdn_example.json` 用于去耦与反谐振。单边电压余量先扣静差、直流压降和纹波，再分配瞬态预算。核查时窗、上升时间和安装电感。示例原配置故意 FAIL，增补结果看 `suggestions.after`，加 `--save-suggested out/pdn_next.json` 可另存增补配置，再用 `python scripts/pdn_decoupling.py out/pdn_next.json` 单独复算。新文件名须未占用，未增补时不会写文件。不要把改善阻抗直接等同改善阶跃。

## 诊断和交付

| 症状 | 优先查证 | 复算与复测 |
|---|---|---|
| 稳态纹波或尖峰过大 | 先分辨探头回路、开关基波、振铃及跳脉冲 | 用短地弹簧在相同带宽复测，复查有效 Cout、ESR、热回路及阻尼 |
| 负载阶跃复位 | 在负载脚和稳压器端同时量测，区分 ESR 阶跃、走线电感与环路恢复 | 固定起止电流与边沿，复查本地去耦、限流、带宽和卸载过冲 |
| 过热或电感啸叫 | 核对模式、波形、损耗分布与磁件偏置 | 看最高温、最大输入与最低输入，重新核温升、效率、饱和及短路恢复 |
| PM/GM 或反谐振风险 | 查单位、控制方式、采样延时、交越点、阻抗峰 | 调整可用补偿或阻尼，固定元件后重扫角点，测 Bode 和负载阶跃 |
| 上电失败或切换掉电 | 查电源合同、浪涌、UVLO、EN/PG、预偏置和反灌 | 分状态复查启动、拔插、低电压与故障保护 |

损耗和磁件用 `references/loss-thermal-and-magnetics.md`。PCB、保护和 EMI 用 `references/protection-emi-pcb.md`。验证按 `references/simulation-and-bench-verification.md`。涉及市电、高压、大电流或电芯，先确定绝缘等级、可用测量设备、保护和故障能量。缺少相关条件时仅作方案分析，保留专业安全评审和认证事项。

完整交付参考 `assets/design_report_template.md` 与 `assets/design_review_checklist.md`。列出需求、假设、证据、各点余量、越限及变更前后、待验证项。不能用放宽用户指标消除 FAIL。数值不足记待核，仿真和实板未做就如实写明。

所有脚本支持 `--json 文件`，详见 `references/agent-integration.md`。退出 0 可含 WARN，1 为 FAIL 或校验错误，2 为命令用法错误或异常。读取本次新生成的 JSON，优先看 checks、角点和缺失信息。PASS 只覆盖已计算项。