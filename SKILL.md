---
name: power-design-assistant
description: 电源设计 AI 助手（Power Design Assistant）：面向硬件工程的电源树全链路设计与调优技能。用于解析多级供电拓扑、上电时序与动态负载谱，核算稳压器/LDO/DC-DC 选型、电感饱和电流、输出纹波、负载阶跃电压跌落（Droop）、环路相位裕度、热耗散余量与去耦网络；当纹波超标或高速负载阶跃下 Droop 越限时，自动重构反馈/补偿参数与去耦电容网络，并生成闭环仿真与实板验证方案。触发词：电源设计、电源树、power tree、power design、DC-DC、buck、boost、buck-boost、LDO、稳压器选型、纹波、droop、负载阶跃、相位裕度、环路补偿、去耦、PDN、power integrity、上电时序、功耗预算、电源完整性、热设计、电感选型、flyback、EMI 滤波。
---

# 电源设计 AI 助手（Power Design Assistant）

把"电源设计"当成一条可计算、可验证、可迭代的链路来处理：**需求 → 电源树 → 选型 → 元件计算 → 环路/动态 → 去耦/PDN → 损耗/热/磁件/保护/EMI/PCB → 闭环仿真或实板复验 → 报告**。任何一步越限都要回到参数或拓扑层重构，并重新验证。

## 何时使用

- 需要从输入电源（USB/适配器/电池/母线）规划多级电源树并做功耗/效率/电流预算
- 为某个负载选 DC-DC / LDO / 负载开关 / 充电器，核算纹波、负载阶跃 Droop、热余量
- 计算 buck/boost/反相 buck-boost 的占空比、电感量、饱和电流、输入/输出电容与纹波
- 设计或复核环路补偿（Type II / Type III）、相位裕度、穿越频率、增益裕度
- 设计高速负载的 PDN 去耦电容网络、目标阻抗、反谐振与负载阶跃跌落
- 出现"纹波超标 / Droop 越限 / 电感饱和 / 温升过高 / 相位裕度不足 / 上电时序冲突"时定位节点并自动重构参数
- 写出芯片/板级电源设计报告、BOM 需求、仿真与实板测试计划

## 工作原则（必须遵守）

1. **以数据手册为准**：本技能的公式和脚本用于方案估算与预检。任何器件选型、极限参数（Vin 绝对最大值、Isat、RθJA、补偿类型、Vref、限流点）必须以对应 datasheet 为准；无法确认时明确标注"待 datasheet 核实"，不得编造数据。
2. **先建模再计算**：没有电源树和负载谱就不要直接选器件。需求缺失时先用显式假设补齐（写进报告"假设"章节），关键缺项（输入源、输入电压范围、各路 Vout/Iout、纹波预算、动态负载 ΔI/di-dt、环境温度、时序要求、成本/面积约束）不足 3 项时先向用户确认。
3. **量化判据，PASS / WARN / FAIL 分级**：每个检查项给出数值、余量和状态，不要只写"满足/不满足"。
4. **越限必须闭环**：发现 FAIL/WARN → 按下方"越限诊断与自动重构"表修改参数或拓扑 → 重新运行脚本复验 → 在报告中记录变更前后对比和改善幅度。
5. **区分事实与估计**：脚本输出是解析模型/一阶近似结果，仿真是模型结果，实板数据才是最终结论。明确标注数据来源（解析/仿真/实测）。
6. **脚本只依赖 Python 3 标准库**（YAML 输入可选依赖 PyYAML）。以下命令均在本技能目录下执行。

## 标准工作流

### 第 1 步：需求与约束收集

整理并输出需求表：输入源与范围（含浪涌/跌落）、各电源轨（名称、Vout、精度、Iout 平均/峰值/睡眠、纹波预算、动态 ΔI 与压摆率）、上电/掉电时序、效率与待机功耗、环境温度与散热条件、板级面积/成本、安规与 EMI 标准、测试与量产约束。

参考：`references/power-tree-and-sequencing.md`（电源树建模与上电时序）。

### 第 2 步：电源树建模与预算（脚本）

将电源树写成 JSON（或 YAML，字段见 `assets/power_tree_example.json`），运行：

```bash
python scripts/power_tree.py assets/power_tree_example.json
python scripts/power_tree.py my_tree.json --json out/tree_result.json
```

输出：各节点平均/峰值电流、稳压器利用率、效率链与整机效率、损耗与预估结温、时序顺序与依赖检查、违规清单（FAIL 时退出码 1）。

检查要点：
- 稳压器峰值利用率 = Iout_peak / I_max：≤ 80% PASS；80–100% WARN；> 100% FAIL
- 温度：Tj = Ta + Ploss × RθJA，Tj ≤ Tj_max − 10 °C 为 PASS，距 Tj_max < 10 °C 为 WARN，超过为 FAIL
- 输入电压范围必须覆盖上游的 Vout 波动（含纹波和瞬态）
- 上电时序：`enable_after` 依赖必须早于本节点；避免循环依赖；软启动与浪涌要匹配上游限流

### 第 3 步：拓扑与稳压器选型

按 `references/topology-and-regulator-selection.md` 的决策树选拓扑（buck / boost / buck-boost / 反相 IBB / SEPIC / flyback / LDO / 负载开关 / 充电器），并输出候选器件对比表（至少 2 个候选）：输入范围、输出能力、控制模式、补偿方式（内部/外部）、fsw、Iq、限流、封装热阻、保护功能、价格与供货。LDO 必须核算压差、功耗与散热；大压差/大电流场景默认优先开关电源。

### 第 4 步：功率级元件计算（脚本）

```bash
# Buck：12 V → 5 V / 2 A / 500 kHz（给定额定 50 mV 纹波、1 A 阶跃 / 50 mV 瞬态预算）
python scripts/smps_design.py --topology buck --vin 12 --vout 5 --iout 2 --fsw 500 \
  --ripple-ratio 0.3 --ripple-mv 50 --esr-mohm 10 --isat 8 --step-a 1 --dv-tran-mv 50 --fc-khz 50 --vref 0.8
# Boost：3.7 V → 12 V / 1 A / 500 kHz
python scripts/smps_design.py --topology boost --vin 3.7 --vout 12 --iout 1 --fsw 500 --ripple-ratio 0.3
# 反相 buck-boost：5 V → -5 V / 1 A
python scripts/smps_design.py --topology ibb --vin 5 --vout 5 --iout 1 --fsw 500
# LDO：5 V → 3.3 V / 0.5 A
python scripts/smps_design.py --topology ldo --vin 5 --vout 3.3 --iout 0.5 --rth-ja 60 --ta 40
```

输出：占空比、电感量与峰值/有效值电流、饱和电流需求、输入/输出电容有效值电流与纹波估算、瞬态压降估算、反馈分压推荐值（E96/E24）、逐项检查与违规项。

关键设计规则（详见 `references/component-sizing.md`）：
- 电感纹波比 ΔIL / Iout：20%–40%（低噪优先 20%–30%）
- 电感饱和电流：Isat ≥ Ipeak × 1.3（最低 ≥ 1.15×，且必须覆盖启动/短路限流峰值）
- 输出纹波预算：ΔVpp = ΔIL/(8·fsw·C) + ΔIL·ESR（buck）；boost/IBB 按 Iout·D/(fsw·C) + ΔIL·ESR
- MLCC 容量按直流偏压/温度/老化降额修正（典型 −20%~−60%，必须以厂商曲线为准）
- 电容耐压降额：建议 ≥ 1.5×~2× 工作电压
- 负载阶跃压降：ΔV ≈ ΔI_step·ESR + max(ΔI_step/(2π·fc·C), 0.5·ΔI_step²·L/((Vin−Vout)·C))（buck CCM）；未给瞬态预算时脚本按 5%·Vout 参考值估算并标注

### 第 5 步：环路补偿与动态响应（脚本）

```bash
# 电压模式 buck + Type III 运放补偿自动设计（fc 目标 50 kHz，PM 目标 60°）
python scripts/loop_analysis.py --mode voltage --topology buck --vin 12 --vout 5 --iout 2 \
  --fsw 500 --l 10e-6 --cout 47e-6 --esr 10e-3 --vref 0.8 --rbot 10e3 --fc 50 --pm 60
# 峰值电流模式 + Type II 跨导补偿（gm_ps 单位 A/V，来自 datasheet/设计工具）
python scripts/loop_analysis.py --mode current --topology boost --vin 3.7 --vout 12 --iout 1 \
  --fsw 500 --l 22e-6 --cout 100e-6 --esr 5e-3 --vref 0.8 --gm-ps 2 --gm-ea 300e-6 --fc 2 --pm 60
```

输出：补偿网络元件值（R/C）、穿越频率 fc、相位裕度 PM、增益裕度 GM、输出阻抗峰值、负载阶跃压降估计，以及 Vin/负载角点下的最差裕度表。

关键判据（详见 `references/loop-compensation.md`）：
- 相位裕度 PM ≥ 45°（推荐 50°–70°）；< 45° WARN，< 30° FAIL
- 增益裕度 GM ≥ 10 dB
- 穿越频率 fc ≤ fsw/5（电压模式推荐 fsw/10；电流模式推荐 fsw/10 以下）；boost/IBB/flyback 还需 fc ≤ fRHP/3（推荐 ≤ fRHP/5）
- 用 `--vin-min/--vin-max/--load-min` 扫角点，报告最差 PM

### 第 6 步：去耦与 PDN（脚本）

```bash
python scripts/pdn_decoupling.py assets/pdn_example.json
python scripts/pdn_decoupling.py assets/pdn_example.json --suggest
```

> 示例 `assets/pdn_example.json` 故意保留了 14.96 MHz 反谐振越限（原始配置 FAIL）；加 `--suggest` 会给出增补方案并将增补后结论变为 PASS，用于演示"越限 → 自动重构 → 复验"流程。实际使用时按 `suggestions.added` 更新 `capacitors` 后重新运行即可得到 PASS。

输出：目标阻抗 Ztarget = ΔV_tran/ΔI_step、全频段阻抗曲线峰值与反谐振点、各频段是否达标、负载阶跃 Droop 时域估计（FFT）、添加电容建议（`--suggest`，按 `candidates` 逐个追加并在 `max_add` 范围内收敛）。JSON 中 `vrm` 支持 `r_mohm/l_nh/bw_khz`（带宽内感性项被环路抑制的近似）。

关键判据（详见 `references/decoupling-and-transient.md`）：
- 关心频段内 max|Z_PDN(f)| ≤ Ztarget（含 ≥ 3 dB 余量更佳）
- 反谐振峰不得高出目标阻抗；相邻容值 decade 错开、ESR 适度阻尼、减小安装电感（多过孔/近负载）
- 大容量 bulk + 中频 MLCC + 高频小容值 MLCC 分层配合，按直流偏压降额后的有效容值计算
- 负载阶跃校核：ΔV_droop ≤ 瞬态预算（如 ±3% Vout），并检查过冲与振铃

### 第 7 步：损耗/热/磁件/保护/EMI/PCB 与验证

- 损耗、热与磁件：`references/loss-thermal-and-magnetics.md`（MOSFET 导通/开关/栅极损耗、RDS(on) 温度系数、电感 DCR/磁芯损耗、iGSE、集肤效应、RθJA 的局限与散热设计、Tj 迭代）
- 输入保护/EMI/PCB：`references/protection-emi-pcb.md`（反接、预充、TVS 浪涌、ESD、hold-up、DM/CM 滤波、Middlebrook 判据、阻尼、IPC-2221 走线/过孔、IEC 60664 爬电/电气间隙、Kelvin 反馈布线）
- 仿真与实板验证：`references/simulation-and-bench-verification.md`（ngspice/LTspice 闭环仿真、平均模型 vs 开关模型、环路注入、Monte Carlo、纹波/负载阶跃/Bode/热/时序/保护实测方法与验收判据）
- 交付物：按 `assets/design_report_template.md` 输出完整报告，并用 `assets/design_review_checklist.md` 逐项自检

## 越限诊断与自动重构

| 症状 (FAIL/WARN) | 优先检查 | 自动重构动作（改完后重跑对应脚本复验） |
|---|---|---|
| 纹波超标 | 电感纹波、Cout 有效容值（DC bias）、ESR、fsw | 增大 L 或 fsw；增加/更换低 ESR Cout；降低纹波比；复核 C_in RMS |
| 负载阶跃 Droop 越限 | ESR 压降、环路 fc、LC 储能、电感电流斜率 | 增 Cout 并降 ESR；提高 fc（检查 PM/GM）；Cff 前馈；必要时加去耦电容或提高 fsw |
| 相位裕度不足 (<45°) | 穿越频率过高、LC 谐振 Q、输出电容 ESR 零 | 降低 fc；提高 Type II/III 相位提升（调整零极点/K 因子）；增大输出电容或 ESR 阻尼；减小 L/C 谐振 Q |
| 穿越频率不足/响应慢 | 补偿增益低、功率级增益低 | 提高补偿增益 Rf/Rc；靠近可行上限重算 fc，并确认 fc ≤ fsw/5、≤ fRHP/3 |
| 增益裕度不足 (<10 dB) | 次极点/采样极点、fsw/2 附近增益 | 减小 fc，限制补偿高频增益（降低 fp 或增 C_p），避开 fsw/2 谐振 |
| 电感饱和 (Isat < Ipeak×1.15) | Ipeak 含纹波与限流、启动电流 | 提高 L 降纹波；提高 Isat 等级；确认电流限流与 OCP；检查磁芯偏置曲线 |
| 温升过高 / Tj 超限 | Ploss、RθJA、RDS(on) 热更新、铜箔面积 | 降低 RDS(on)/开关损耗（fsw/L 权衡）；改大封装或加散热过孔/铜区；降额使用；必要时 2×并联或换拓扑 |
| 稳压器利用率 >80% | 峰值电流、限流点、电感饱和 | 换更大 Iout 等级器件或多相/并联；降低峰值负载；核算限流与软启动 |
| 上电时序冲突/浪涌过大 | EN/PG 依赖、软启动、输入电容 | 重排 enable_after；加大软启动；加 RC 延时/时序控制器；升级为带 PG 的稳压器 |
| PDN 反谐振/阻抗峰 | 容值配比、ESR、安装电感 | 增加中间容值去耦；给 bulk 电容串/并阻尼电阻；减小过孔回路电感；移动电容靠近负载 |
| 效率偏低 | 开关损耗、DCR、Iq、二极管/Vf | 降 fsw、选低 DCR/低 Qg 器件、同步整流、轻载 PFM/低 Iq 器件 |

**重构循环模板**：运行脚本 → 记录违规项 → 按表选择 1–2 项改动 → 更新参数 JSON/命令 → 重跑 → 输出"变更前/后"指标对比 → 重复直到无 FAIL，WARN 需说明取舍。

## 输出约定

最终交付一份 Markdown 报告（模板见 `assets/design_report_template.md`），必须包含：
1. 需求与假设（标注待确认项）
2. 电源树与功耗预算表（含效率链、整机效率、利用率）
3. 选型对比与结论（含 datasheet 核实状态）
4. 元件计算表（含公式、取值、标准值建议）
5. 环路/动态/去耦检查表（含各角点最差裕度、PASS/WARN/FAIL）
6. 损耗与热预算表
7. 违规项、重构记录与改善幅度
8. 验证计划（仿真 + 实板测试项、判据、仪器设置）
9. 风险与待办（datasheet 核实、实测修正）

## 脚本速查

| 脚本 | 用途 | 主要输入 |
|---|---|---|
| `scripts/power_tree.py` | 电源树预算/效率链/热/时序检查 | JSON/YAML 电源树 |
| `scripts/smps_design.py` | buck/boost/IBB/LDO 元件计算与检查 | CLI 参数或 `--design x.json` |
| `scripts/loop_analysis.py` | 环路补偿综合 + Bode 裕度 + 负载阶跃 | CLI 参数 |
| `scripts/pdn_decoupling.py` | PDN 阻抗/反谐振/阶跃 Droop/去耦增补建议 | JSON（含 capacitors/candidates） |

**机器可读接口（供智能体/自动画图调用）**：所有脚本支持 `--json <file>` 输出严格合法 JSON（顶层含 `tool`、`schema_version`、`overall` 与 `checks[{status,item,detail}]`；`inf/nan` 会输出为 `null`）。退出码：`0` = 无 FAIL（可含 WARN）；`1` = 存在 FAIL，或脚本校验/运行错误（stderr 给出原因，如缺字段、拓扑不可行）；`2` = CLI 参数用法错误（argparse）或未预期异常。详细字段契约、编排流程与自动画图数据映射见 `references/agent-integration.md`。调用脚本时应以 JSON 为准，不要解析人类可读文本。

## 参考文档索引

- `references/power-tree-and-sequencing.md`：多级拓扑解析、预算、动态负载谱、上电时序
- `references/topology-and-regulator-selection.md`：拓扑决策树、稳压器/LDO 选型参数
- `references/component-sizing.md`：buck/boost/IBB/LDO 公式、电容/电感/分压计算与算例
- `references/loop-compensation.md`：小信号模型、Type II/III、K 因子、裕度判据与调试
- `references/decoupling-and-transient.md`：目标阻抗、去耦网络、反谐振、Droop 物理量
- `references/loss-thermal-and-magnetics.md`：损耗、热、电感/变压器磁设计
- `references/protection-emi-pcb.md`：输入保护、TVS/ESD、EMI 滤波、PCB 规则
- `references/simulation-and-bench-verification.md`：闭环仿真、Monte Carlo、实板测试与判据
- `references/agent-integration.md`：智能体集成契约（JSON 字段、退出码、编排流程、自动画图数据映射）
- `references/sources.md`：本技能知识提炼自哪些开源项目/资料

## 边界与免责

- 本技能不替代 datasheet、厂商设计工具（如 TI WEBENCH、LTpowerPlanner、ADI LTpowerCAD 等）与安规/认证流程，也不替代实板测试。
- 默认工作在 IEEE 1554 / IPC-9592 类工程方法论下：先量测、后假设；仿真与实测差异必须记录并回归模型。
- 模拟/建模结果仅在一阶模型假设范围内有效（详见各参考文档末尾的"模型边界"）。
