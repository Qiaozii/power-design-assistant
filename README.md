# 电源设计 AI 助手 · Power Design Assistant

> 一个面向硬件工程的 Agent Skill（`SKILL.md` 开放标准）：把**电源树全链路设计、核算、越限诊断与自动重构**变成可执行的工作流。

[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-SKILL.md-blue)](https://agentskills.io)
[![Python](https://img.shields.io/badge/Python-3.9%2B%20stdlib-green)](https://www.python.org)

## 它能做什么

- **电源树解析与预算**：多级供电拓扑、动态负载谱（sleep/active/peak + ΔI/di-dt）、效率链、整机效率、电流/热余量、上电时序依赖检查
- **拓扑与稳压器选型**：Buck / Boost / IBB / Buck-Boost / SEPIC / Flyback / LDO / 充电器 / 负载开关决策树 + 候选对比清单
- **功率级计算**：占空比、电感纹波/饱和电流、输入输出电容 RMS 与纹波、反馈分压（E24/E96）、瞬态 Droop
- **环路补偿**：电压模式 Type III（K 因子 + 运放网络综合）、峰值电流模式 Type II（OTA 综合），自动扫 Vin/负载角点给出最差 PM/GM/fc
- **去耦与 PDN**：目标阻抗、容值组并联阻抗、反谐振峰、FFT 负载阶跃时域 Droop、贪心增补去耦电容建议
- **越限自动重构**：纹波 / Droop / PM / Isat / 温升 / 时序越限 → 定位节点 → 改参数 → 重跑复验 → 输出改善幅度
- **验证闭环**：损耗/热/磁件/保护/EMI/PCB 规则 + 闭环仿真与实板测试计划 + 设计报告模板与评审清单

## 目录结构

```text
.
├── SKILL.md                          # 技能主文件（Agent 读取的入口）
├── README.md
├── LICENSE
├── references/                       # 按需加载的领域知识（渐进式披露）
│   ├── power-tree-and-sequencing.md
│   ├── topology-and-regulator-selection.md
│   ├── component-sizing.md
│   ├── loop-compensation.md
│   ├── decoupling-and-transient.md
│   ├── loss-thermal-and-magnetics.md
│   ├── protection-emi-pcb.md
│   ├── simulation-and-bench-verification.md
│   ├── agent-integration.md          # 智能体集成契约（JSON 输出/退出码/自动画图数据接口）
│   └── sources.md                    # 提炼自哪些开源项目
├── scripts/                          # 纯 Python 标准库，无第三方依赖，全部支持 --json
│   ├── power_tree.py                 # 电源树预算/效率/热/时序
│   ├── smps_design.py                # Buck/Boost/IBB/LDO 元件计算与检查
│   ├── loop_analysis.py              # 环路补偿综合 + Bode 裕度 + 负载阶跃
│   └── pdn_decoupling.py             # PDN 阻抗/反谐振/FFT Droop/去耦建议
├── tests/
│   └── test_skill.py                 # 35 项回归测试（公式、边界、JSON 契约、文档结构）
└── assets/
    ├── power_tree_example.json       # 电源树示例（USB-C 5V → 1V2/3V3→1V8）
    ├── pdn_example.json              # PDN 示例（0.9V / 8A SoC 核电压轨）
    ├── design_report_template.md     # 设计报告模板
    └── design_review_checklist.md    # 设计评审清单
```

## 快速开始

只需要 Python 3（脚本零第三方依赖；YAML 电源树可选 PyYAML）。

```bash
# 1) 电源树预算 + 热 + 时序检查
python scripts/power_tree.py assets/power_tree_example.json

# 2) Buck 12V→5V/2A/500kHz 元件计算与检查
python scripts/smps_design.py --topology buck --vin 12 --vout 5 --iout 2 --fsw 500 \
  --ripple-ratio 0.3 --ripple-mv 50 --esr-mohm 10 --isat 8 --step-a 1 --dv-tran-mv 50 --fc-khz 50

# 3) 电压模式 Buck Type III 补偿综合与角点裕度
python scripts/loop_analysis.py --mode voltage --topology buck --vin 12 --vout 5 --iout 2 \
  --fsw 500 --l 10e-6 --cout 47e-6 --esr 10e-3 --vref 0.8 --rbot 10e3 --fc 50 --pm 60

# 4) PDN 阻抗 + 负载阶跃 + 去耦增补建议
python scripts/pdn_decoupling.py assets/pdn_example.json --suggest

# 5) 所有脚本都支持 --json 输出严格合法 JSON（便于智能体/自动化解析）
python scripts/power_tree.py assets/power_tree_example.json --json out/tree.json

# 6) 运行回归测试
python -m unittest discover -s tests -v
```

也可以把本仓库当作技能安装到你的 Agent：

- **Trae / Claude Code / Codex / Cursor / Copilot 等**：将整个文件夹复制到对应 skills 目录（或直接引用仓库路径），Agent 会在匹配到触发词时自动读取 `SKILL.md`。
- **直接对话**：把 `SKILL.md` 的内容或 `raw SKILL.md` 链接粘贴给支持 skills 的 Agent。

## 示例输出（节选）

`loop_analysis.py`（命令 3）：

```text
状态  检查项              说明
----  ------------------  ---------------------------------------
OK    相位裕度(最差角点)  PM_min = 58.6° ≥ 45°
OK    增益裕度(最差角点)  GM 未穿越 -180°（> 60 dB）
OK    穿越频率            fc = 50 kHz ≤ fsw/5 = 100 kHz
```

加上 `--step-a 1 --dv-tran-mv 50` 后，同一设计会识别出 Droop 越限（`ΔV ≈ 77.7 mV > 预算 50 mV`）→ 按 `SKILL.md` 的"越限诊断与自动重构"表增大 Cout / 降低 ESR / 提高 fc → 重跑复验 → 记录改善幅度。

## 智能体集成与自动画图

所有脚本面向自动化设计：离线、无第三方依赖、无交互、输出确定性、退出码语义固定（`0`=无 FAIL，`1`=FAIL 或校验/运行错误，`2`=CLI 用法错误/未预期异常），并且 `--json` 输出严格 JSON（不含 `NaN`/`Infinity`，字段与契约见 [`references/agent-integration.md`](references/agent-integration.md)）。`power_tree` 的 JSON 已包含源、级、输出轨、负载与依赖关系，可直接映射为 Mermaid/Graphviz/SVG 电源树图；`smps_design`、`loop_analysis`、`pdn_decoupling` 的 `recommendations`/`components`/`suggestions` 字段可作为后续自动绘制原理图与去耦布局的数据输入。

## 设计依据与致谢

技能中的公式、检查项与工程流程提炼自 GitHub 上 30+ 个开源电源设计项目（`satishgaurav/powerstage`、`mehdi-belhaj-eea/hardware-design-kit`、`srinikethpr/buck-converter`、`fangteng0505/buck-design-lab`、`hamedsargoli/Flyback-Designer`、`smariel/PTree`、`gerhardmalberg/pcb-pi-lab`、`kosokno/LTspicePowerSim`、`ethz-pes/AI-mag` 等），完整清单见 [`references/sources.md`](references/sources.md)。

> 免责声明：本技能用于方案估算、预检与流程组织，不能替代器件 datasheet、厂商设计工具、安规/认证流程与实板测试。
