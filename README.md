# 电源设计 AI 助手 · Power Design Assistant

> 一个面向硬件工程的 Agent Skill（`SKILL.md` 开放标准）：把**电源树全链路设计、核算、越限诊断与自动重构**变成可执行的工作流。

[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-SKILL.md-blue)](https://agentskills.io)
[![Python](https://img.shields.io/badge/Python-3.9%2B%20stdlib-green)](https://www.python.org)

## 先试这几个问题

在 Codex 中可以直接说：

- “用 $power-design-assistant 查 24 V 转 5 V / 3 A，输入 9–36 V。给我原厂参考设计、输入角点、最小导通时间和需确认的参数。”
- “找两份带 PCB 的 CH224K 或 STUSB4500 设计，说明没有协商到目标电压时负载怎么处理。”
- “2.7–4.2 V 单节锂电稳压到 3.3 V，峰值 600 mA。用原理图和资料排除不合适的候选。”
- “这块板加负载后重启，请区分电源源端、走线和环路造成的跌落，列出测点和验收条件。”

## 案例库与工具

2026-12-25 核对的资料快照收录 **59 个案例**。完整原文保留在出处，本地可检索证据摘要、迁移限制和链接。点击原始资料需要联网。旧项目清单另存于 [sources.md](references/sources.md)，未计入本次案例数量。

**[下载离线案例库](https://github.com/Qiaozii/power-design-assistant/raw/refs/heads/main/assets/power-design-cases.html)** · 保存后用浏览器打开，即可按型号、关键词、来源或输入输出电压筛选，无需安装 Python。已下载仓库的用户可直接打开 [assets/power-design-cases.html](assets/power-design-cases.html)。

| 入口 | 内容 |
|---|---|
| [板级与器件 17 例](references/board-designs.md) | 从 Buck、Boost、IBB、四开关、LDO 到 MPPT、eFuse、ESP32-S3 |
| [GitHub 22 例](references/github-hardware.md) | 20 个硬件项目、1 个数字控制固件和 1 个 LTspice 例库，均按提交定位 |
| [厂商设计 20 例](references/industry.md) | FPGA、车载、PoE、工业、隔离、LED、USB PD、PFC/LLC |
| [场景复核](references/application-review.md) | 24 V 电源带宽敏感度、锂电路径、热插拔与测量 |
| [技能入口](SKILL.md) | 任务选择、命令、公式和模型边界索引 |
| [报告](assets/design_report_template.md) · [评审清单](assets/design_review_checklist.md) | 记录来源、试验、裕量与待核条件 |

在本目录用单行命令运行，适用于 PowerShell。多词查询取交集，支持型号、编号或中英文关键词。直流电压筛选只覆盖 19 个已标注输入和固定输出的工况，输出负压请用负号。结果不足请按拓扑补搜。检索命中仅代表资料相关。

```text
python scripts/cases.py --source github 充电
python scripts/cases.py --vin 24 --vout 5 --detail
python scripts/cases.py BD09
python scripts/cases.py --source industry 反激 --json out/flyback.json
python scripts/smps_design.py --design assets/bd01_buck.json
python scripts/smps_design.py --design assets/bd06_boost.json
python scripts/smps_design.py --design assets/bd09_ibb.json
python scripts/smps_design.py --design assets/bd11_ldo.json
```

示例中的默认参数只用于估算。BD09 复现厂商最低输入点的峰值电流约 0.672 A、最小有效输出电容约 9.58 µF。以下两行演示只变更有效电容，50 kHz 带宽下单项跌落估计 77.73→41.83 mV。第一行预期 FAIL，第二行仍有占空比提示，不能视为已验证实板。

```text
python scripts/smps_design.py --design assets/buck_step.json
python scripts/smps_design.py --design assets/buck_step.json --cout-uf 100
```

## 快速开始

建议使用 Python 3.9 或更高版本（脚本零第三方依赖；YAML 电源树可选 PyYAML）。

```bash
# 1) 电源树预算 + 热 + 时序检查
python scripts/power_tree.py assets/power_tree_example.json

# 2) Buck 12V→5V/2A/500kHz 元件计算与检查
python scripts/smps_design.py --topology buck --vin 12 --vout 5 --iout 2 --fsw 500 --ripple-ratio 0.3 --ripple-mv 50 --esr-mohm 10 --isat 8 --step-a 1 --dv-tran-mv 50 --fc-khz 50

# 3) 电压模式 Buck Type III 补偿综合与角点裕度
python scripts/loop_analysis.py --mode voltage --topology buck --vin 12 --vout 5 --iout 2 --fsw 500 --l 10e-6 --cout 47e-6 --esr 10e-3 --vref 0.8 --rbot 10e3 --fc 50 --pm 60

# 4) PDN 阻抗 + 负载阶跃 + 去耦增补建议
python scripts/pdn_decoupling.py assets/pdn_example.json --suggest

# 5) 所有脚本都支持 --json 输出严格合法 JSON（便于智能体/自动化解析）
python scripts/power_tree.py assets/power_tree_example.json --json out/tree.json

# 6) 运行回归测试
python -m unittest discover -s tests -v
```

也可以把本仓库当作技能安装到你的 Agent：

- **Trae / Claude Code / Codex / Cursor / Copilot 等**：将整个文件夹复制到对应 skills 目录（或直接引用仓库路径），Agent 会在匹配到触发词时自动读取 `SKILL.md`。
- **直接对话**：引用完整技能目录，保留 scripts、references、assets 的相对位置。

## 示例输出（节选）

`loop_analysis.py`（命令 3）：

```text
状态  检查项              说明
----  ------------------  ---------------------------------------
OK    相位裕度(最差角点)  PM_min = 58.6° ≥ 45°
OK    增益裕度(最差角点)  扫描未见 −180° 交点，GM 未量化
OK    穿越频率            fc_max ≈ 50.18 kHz ≤ fsw/5 = 100 kHz
```

加上 `--step-a 1 --dv-tran-mv 50` 后，同一设计会识别出 Droop 越限（`ΔV ≈ 77.7 mV > 预算 50 mV`）→ 按诊断表增大 Cout / 降低 ESR / 提高 fc → 重跑复验 → 记录改善幅度。

## 智能体集成与自动画图

所有脚本面向自动化设计：离线、无第三方依赖、无交互、输出确定性、退出码语义固定（`0`=无 FAIL，`1`=FAIL 或校验/运行错误，`2`=CLI 用法错误/未预期异常），并且 `--json` 输出严格 JSON（不含 `NaN`/`Infinity`，字段与契约见 [`references/agent-integration.md`](references/agent-integration.md)）。`power_tree` 的 JSON 已包含源、级、输出轨、负载与依赖关系，可直接映射为 Mermaid/Graphviz/SVG 电源树图；`smps_design`、`loop_analysis`、`pdn_decoupling` 的 `recommendations`/`components`/`suggestions` 字段可作为后续自动绘制原理图与去耦布局的数据输入。

## 设计依据与致谢

技能中的公式、检查项与工程流程提炼自 GitHub 上 多个电源设计项目（`satishgaurav/powerstage`、`mehdi-belhaj-eea/hardware-design-kit`、`srinikethpr/buck-converter`、`fangteng0505/buck-design-lab`、`hamedsargoli/Flyback-Designer`、`smariel/PTree`、`gerhardmalberg/pcb-pi-lab`、`kosokno/LTspicePowerSim`、`ethz-pes/AI-mag` 等），完整清单见 [`references/sources.md`](references/sources.md)。

> 免责声明：本技能用于方案估算、预检与流程组织，不能替代器件 datasheet、厂商设计工具、安规/认证流程与实板测试。
