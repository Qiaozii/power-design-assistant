# 智能体集成契约与自动画图数据接口

本文件面向"把本技能接入智能体（Agent）实现自动设计 / 自动画图"的场景，定义脚本的命令行契约、输入/输出 JSON 字段、退出码与数据映射。**调用脚本时应只依赖 `--json` 输出与退出码，不要解析人类可读文本。**

## 1. 通用约定

- **离线、零第三方依赖**：仅 Python 3 标准库；无网络请求、无交互输入；输出确定性（相同输入 → 相同结果，无随机数）。
- **UTF-8 输出**：脚本内部已对 stdout/stderr 做 UTF-8 配置；Windows 下建议设置 `PYTHONUTF8=1`。
- **单位约定**（注意不同脚本的输入单位）：
  - `loop_analysis.py`：SI 单位（`--l` H、`--cout` F、`--esr` Ω、`--fsw/--fc` kHz、电压 V、电流 A）
  - `power_tree.py`：JSON 中 `*_ma` mA、`*_ms` ms、电压 V、电流 A、`rth_ja` °C/W、`ambient_c/ta_c/tj_max` °C
  - `smps_design.py`：CLI 中 `fsw` kHz、`esr-mohm` mΩ、`isat` A、`l-uh` µH、`cout-uf` µF、`ripple-mv` mV、`fc-khz` kHz、其余 SI
  - `pdn_decoupling.py`：JSON 中 `*_uf` µF、`*_mohm` mΩ、`*_nh` nH、`*_mv` mV、`*_ns` ns、`*_khz` kHz、`*_us` µs
- **退出码**：`0` = 无 FAIL（PASS 或 WARN）；`1` = 存在 FAIL **或** 校验/运行错误（如缺字段、重复轨名、拓扑不可行、`i_step<=0`，原因见 stderr 文本）；`2` = CLI 参数用法错误（argparse）或未预期异常。
  - 注意：`power_tree.py` 中未匹配的输入/缺字段、YAML 缺少 PyYAML 等通过 `SystemExit("原因")` 退出（退出码 1，stderr 打印原因）。
  - `pdn_decoupling.py --suggest` 的退出码仍反映**原始配置**（输入配置 FAIL 时退出 1）；增补后结论见 `suggestions.after.overall`。
- **严格 JSON**：`--json` 输出保证是标准 JSON（不含 `NaN` / `Infinity` / `-Infinity`；无穷大或未定义数值写成 `null`）。
- **通用信封字段**：

| 字段 | 含义 |
|---|---|
| `tool` | 脚本标识：`cases` / `power_tree` / `smps_design` / `loop_analysis` / `pdn_decoupling` |
| `schema_version` | 当前 `"1.0"`；字段只增不改，破坏性变更会递增版本 |
| `overall` | `"PASS"` / `"WARN"` / `"FAIL"`（由 `checks` 汇总） |
| `checks` | 数组，元素为 `{ "status": "ok"|"warn"|"fail", "item": "...", "detail": "..." }`；智能体据此决定是否重构及重构对象 |

## 2. 各脚本输入/输出字段

### 2.0 `cases.py`

`python scripts/cases.py [关键词 ...] [--source board|github|industry] [--vin V] [--vout V] [--detail] [--json out.json]`。返回 count、results 以及查询条件。每条有 id、title、source、evidence、review、links、file、preset 与 dc。dc 为空表示未按直流输入及固定输出建索引，非空为 [低端, 高端, [带符号输出档]]。输入电压点和区间仅代表资料中的条件，不能保证任意组合均可带满载。未命中返回 WARN 和空列表。检索 PASS 仅指发现资料。

### 2.1 `power_tree.py`

命令：`python scripts/power_tree.py <tree.json|yaml> [--json out.json]`

**输入 JSON 字段**

| 路径 | 必填 | 说明 |
|---|---|---|
| `project` | 否 | 项目名 |
| `ambient_c` | 否 | 环境温度 °C（默认 25） |
| `sources[]` | 是 | `{id, name?, v_nom, v_min?, v_max?, i_max?}` |
| `stages[]` | 是 | `{id, name?, type, input, output, v_out, v_in_min?, v_in_max?, dropout_mv?, i_max?, efficiency?(number 或 {nom,peak,light}), iq_ma?, rth_ja?, tj_max?, ta_c?, sequence_order?, enable_after?[], enable_delay_ms?, soft_start_ms?, loads[]}` |
| `stages[].loads[]` | 否 | `{name?, i_avg, i_peak?, i_sleep?, duty?, di_dt_a_us?}`（也接受 `i_nom`/`i_typical` 作为 `i_avg` 别名） |

`input` 可以是 `sources[].id`、上游 `stages[].output` 或上游 `stages[].id`；`enable_after` 可引用 stage id 或输出轨名。

**输出 JSON 字段**

| 字段 | 说明 |
|---|---|
| `stages[]` | `{id, name, type, input, output, v_out, vin_nom, iout_avg, iout_peak, iout_sleep, i_max, util_peak, iin_avg, iin_peak, iin_sleep, pout_avg, pin_avg, ploss, tj, loads[{name,i_avg,i_peak,i_sleep,duty,di_dt_a_us}], checks[]}` |
| `sources[]` | `{id, v_nom, i_avg, i_peak, i_sleep, p_avg, i_max, status, detail}` |
| `sequencing[]` | `{order, id, rail, v_out, delay_ms, cum_ms, enable_after, soft_start_ms}` |
| `total_input_power_w` / `terminal_load_power_w` | 总输入功率 / 终端负载功率 W |
| `overall_efficiency` | 终端负载功率 / 输入功率（可能为 `null`） |
| `checks[]` / `overall` | 见通用约定 |

### 2.2 `smps_design.py`

命令：`python scripts/smps_design.py --topology buck|boost|ibb|ldo ... [--design cfg.json] [--json out.json]`
（`--design` 读取 JSON 配置，CLI 显式传入的参数会覆盖 JSON 中的同名字段；字段名 = CLI 参数名去掉 `--`，连字符改下划线，如 `ripple_mv`、`isat`、`l_uh`、`rth_ja`。）

**主要输出 JSON 字段**

| 字段 | 说明 |
|---|---|
| `topology` | `buck` / `boost` / `ibb` / `ldo` |
| `inputs` | 回显输入配置，未提供的参数可能采用脚本内部默认值 |
| `recommendations` | 选型需求：`l_uh, l_req_uh, isat_req_a, irms_a, i_sw_rms_a, i_rect_rms_a, v_sw, cin_rms_a, cout_rms_a, cout_uf, cout_req_uf, cout_req_tran_uf, cout_vrating_min, cin_vrating_min, rtop_k, rbot_k, vout_set`；LDO 为 `ploss_w, efficiency, headroom_mv, tj, iout_max_thermal` |
| `result` | 数值结果（便于直接绑定到画图/计算）：SMPS：`D, fsw_khz, L_uh, delta_i_a, ripple_ratio, i_peak_a, i_valley_a, i_rms_a, i_sw_rms_a, i_rect_rms_a, v_sw_v, cin_rms_a, cout_rms_a, cout_uf, ripple_mv, droop_mv, isat_req_a, rtop_kohm, rbot_kohm, vout_set_v`；LDO：同 `recommendations` |
| `notes[]` | 自动取值（E24 向上取整等）说明 |
| `checks[]` / `overall` | 见通用约定 |

兼容性：根级仍保留 `D, L_H, delta_i, i_peak, i_rms, cout_uf, ripple_v, droop_v` 等旧键（可能为 `null`）。

SMPS 的 assumptions 记录若干关键估算参数，recommendations.isat_meets_steady_target 仅表示给出的 Isat 达到稳态 Ipk×1.3 经验目标。目标未知或未达到均为 false。顶层 result 为标称点，提供电压范围时 SMPS 增加 corners，含各点 vin、checks 和计算值。推荐应力在所扫点取大值，主表的纹波和占空比仍是标称值。增加 il_avg_a、iout_crit_a、ton_ns、toff_ns、ripple_esr_mv、ripple_cap_mv。可填 ton_min_ns、toff_min_ns、ilim_min、ilim_max（后两者单位 A，仅峰值限流）。LDO 在 vin_hot_v 核热，效率按标称输入。拓扑不支持给定范围时返回 FAIL 和空结果，禁止继续提取元件。JSON 输入使用下划线，未知字段报错。明确给定的纹波和瞬态预算只要被超过即 FAIL。

### 2.3 `loop_analysis.py`

命令：`python scripts/loop_analysis.py --mode voltage|current --topology buck|boost|ibb --vin ... --vout ... --iout ... --fsw ... --l ... --cout ... [--json out.json]`
（`voltage` 模式仅支持 `buck`；`current` 模式需 `--gm-ps`。）

**主要输出 JSON 字段**

| 字段 | 说明 |
|---|---|
| `mode` / `topology` | `voltage` / `current`；`buck` / `boost` / `ibb` |
| `D, Rload, fp_hz, fesr_hz, frhp_hz` | 电流模式功率级参数（`frhp_hz` 对 buck 为 `null`） |
| `f0_lc_hz, Q, f_esr_hz` | 电压模式 LC/ESR 参数；`Q` 也出现在电流模式 buck 中 |
| `fc_target_hz, pm_target_deg` | 设计目标 |
| `gain_at_fc_db, plant_phase_at_fc_deg, phase_boost_deg, K, fz_hz` | K 因子综合中间量；补偿极点键：电压模式 `fp_hz`、电流模式 `fp_comp_hz` |
| `components` | 电压模式：`Ri_ohm, Rz_ohm, Cz_f, Rf_ohm, Cf_f, Cp_f`；电流模式：`gm_ea_s, Rc_ohm, Cc_f, Cp_f` |
| `nominal` | `{fc, pm, gm}`（`gm` 可能为 `null` 表示扫描未见 −180° 交点，不能推断具体下界） |
| `corners[]` | `{vin, iout, fc, pm, gm, crossings, fc_high, [frhp]}`（数值可能为 `null`） |
| `worst` | `{pm, gm, fc_min, fc_max}` |
| `dynamic` | 当传入 `--step-a` 时存在：`{droop_v, z_cl_max_ohm, f_zmax_hz, esr_drop_v, charge_drop_v, slew_drop_v}` |
| `checks[]` / `overall` | 见通用约定 |

### 2.4 `pdn_decoupling.py`

加 `--save-suggested 新文件.json` 隐含 `--suggest`。有增补时另存可复算的配置，保留安装电感和原单位并扣减候选的剩余数量。建议原始数据为 `suggestions.replay_config`，无增补时为 null。直接把 added 塞进 capacitors 会造成字段与单位错误。

命令：`python scripts/pdn_decoupling.py <pdn.json> [--suggest] [--json out.json]`

**输入 JSON 字段**

| 路径 | 说明 |
|---|---|
| `rail, v_nom, i_load_max, i_step` | 轨名、标称电压、最大负载（可选，用于合理性提醒）、负载阶跃 ΔI（A，必填） |
| `ripple_budget_mv, transient_budget_mv` | 纹波预算（信息字段）、瞬态预算 mV（必填，用于算 `Z_target`） |
| `vrm` | `{r_mohm, l_nh, bw_khz?}`；`bw_khz` 给定时低于带宽的感性项按 `f/(f+bw)` 衰减（闭环抑制近似） |
| `capacitors[]` | `{name, c_uf, esr_mohm, esl_nh, mount_nh, derate_pct, count}` |
| `candidates[]` | 同 capacitor 字段 + `max_add?`（允许追加的最大颗数）；用于 `--suggest` 贪心增补（每次 +1 颗） |
| `sweep` | `{f_min_hz, f_max_hz, points_per_decade}` |
| `eval_band_hz` | `[f_low, f_high]` 关心频段（默认 `[f_min, f_max]` 中不超过 1e8） |
| `step_rise_ns` | 顶层，线性边沿的完整持续时间，需小于周期的 1/4，至少 4 个采样点，建议更密 |
| `step_response` | `{span_us, fft_points}`（`fft_points` 会向上取 2 的幂） |
| `suggest_max_steps` | `--suggest` 最多迭代步数（默认 40） |

**输出 JSON 字段**

| 字段 | 说明 |
|---|---|
| `rail, v_nom, vrm, i_step, transient_budget_mv, ripple_budget_mv` | 回显输入 |
| `z_target_ohm` | `transient_budget_mv·1e-3 / i_step` |
| `band_hz` | 评估频段 |
| `capacitors[]` | 预处理后的电容组：`{name, c_nom_uf, c_eff_f, esr_ohm, l_h, derate_pct, count, srf_hz}` |
| `sweep` | `{f_max_hz, z_max_ohm, peaks: [[f, abs(Z)], ...]}` |
| `step` | `{v_peak_droop_mv, v_overshoot_mv, v_final_mv, t_peak_us, t_settle_us, settle_exceeds_window, f_ring_hz, n, dt, df}` |
| `suggestions` | 无 `--suggest` 时为 `null`；否则 `{added[{name,count,c_eff_f,esr_ohm,l_h,c_nom_uf,derate_pct}], log[], final_caps, replay_config, before_z_max, before_f_max, after{z_max_ohm,f_max_hz,v_peak_droop_mv,t_settle_us,f_ring_hz,overall,checks[]}|null, note?}` |
| `checks[]` / `overall` | 仅原始配置的检查与结论，增补检查单列在 `suggestions.after.checks` |

## 3. 智能体推荐编排流程

```text
1. 需求收集：输入源、电压范围、各轨 Vout/Iout(avg/peak/sleep)/纹波/动态 ΔI/di-dt、时序、Ta、标准、成本
2. 写 power_tree.json → power_tree.py --json out/tree.json
   - 解析 checks / stages[].checks / sources[].status（status=fail → 先重构：换更大 I_max / 降负载 / 改拓扑 / 散热）
3. 对每条需要核算的电源轨：
   a. 选拓扑（reference: topology-and-regulator-selection.md）
   b. smps_design.py --json out/rail_<i>.json
      - 若 fail：按 SKILL.md 越限表改参数（Cout、L、fsw、Isat、Vref/Rbot）重跑
   c. loop_analysis.py --json out/loop_<i>.json（若为电压模式或已知 gm_ps）
      - 若 pm/fc/gm fail：降低 fc 或换算补偿网络后重跑
      - 仅外补偿峰值电流模式且已知 gm_ps 时用 --mode current。内补偿查厂商 L/C 和稳定区间
   d. 高速轨（动态负载 ΔI 大/di-dt 高）：
      pdn_decoupling.py pdn_<i>.json --json out/pdn_<i>.json
      - 若 fail：用 --save-suggested out/new.json 另存建议再复核。无方案或仍越限需回查布局、模型和预算
4. 生成交付物：
   - design_report.md（用 assets/design_report_template.md + 各 JSON 数值）
   - 电源树图 / 接口框图（用 power_tree JSON）
   - 元件清单/原理图草稿数据（用 smps_design.result/recommendations + loop_analysis.components）
   - 验证计划（assets/design_review_checklist.md）
```

**解析建议**：不要用正则解析 stdout 表格；始终读取 `--json`。`checks[].status == "fail"` 为阻塞项；`"warn"` 需在报告中写明取舍；`null` 视为无穷/缺省（如 `gm: null` 表示未穿越 −180°）。

## 4. 自动画图数据接口

### 4.1 当前已具备的数据

| 图/产物 | 数据来源 | 映射方法 |
|---|---|---|
| 电源树拓扑图（Mermaid / Graphviz / SVG） | `power_tree` JSON 的 `sources[]`、`stages[]`、`stages[].loads[]`、`sequencing[]` | 节点：source、stage、rail、load；边：`stage.input → stage.output`（攻击上节点 `input` 字符串匹配 source id 或上游 `output`）、`stage.output → load`；标签：`v_out`、`iout_avg/iout_peak`、`type`、`overall_efficiency`；时序图按 `sequencing[].order` |
| 原理图草稿数据（功率级） | `smps_design` JSON 的 `result/recommendations/inputs` | 输入源、开关管（应力 `v_sw_v/i_peak_a`）、电感（`L_uh`，`isat_req_a`，`irms_a`）、输入/输出电容（`cout_uf`，`cin_rms_a`）、反馈分压（`rtop_kohm/rbot_kohm/vout_set_v`）；拓扑决定连线（buck 高边开关 + 同步/二极管整流 + LC 输出；boost 低边开关 + 升压电感 + 整流 + Cout；IBB 接法按参考文档） |
| 环路补偿网络 | `loop_analysis` JSON 的 `components` | 电压模式 Type III：`Zin = Ri(Rtop) || (Rz+Cz)`、`Zf = Cp || (Rf+Cf)` 接在 FB–COMP 之间；电流模式 Type II：OTA + `Zc = (Rc+Cc) || Cp` |
| 去耦/布局约束表 | `pdn_decoupling` JSON 的 `capacitors/sweep/step/suggestions` | 每颗/组电容的容值、ESR、ESL、安装电感、数量、数量/位置优先级（小封装近引脚、多过孔、电源地回路面积），用于生成布局约束/检查清单 |

### 4.2 电源树 Mermaid 示例（来自 `assets/power_tree_example.json`）

```mermaid
flowchart LR
  USB_C["USB_C<br/>5 V, max 3 A"] --> U2["U2 Buck 5→1.2 V<br/>Iout 1.8/3.2 A, Imax 6 A"]
  U2 --> RAIL_1V2(("1V2"))
  RAIL_1V2 --> LOAD_CORE["SoC Core<br/>avg 1.8 A / peak 3.2 A"]
  USB_C --> U1["U1 Buck 5→3.3 V<br/>Iout 0.47/0.73 A, Imax 3 A"]
  U1 --> RAIL_3V3(("3V3"))
  RAIL_3V3 --> LOAD_IO["3V3 外设/IO<br/>avg 0.35 A / peak 0.55 A"]
  RAIL_3V3 --> U3["U3 LDO 3.3→1.8 V<br/>Iout 0.12/0.18 A, Imax 0.5 A"]
  U3 --> RAIL_1V8(("1V8"))
  RAIL_1V8 --> LOAD_ANA["1V8 模拟/传感器<br/>avg 0.12 A / peak 0.18 A"]
```

### 4.3 真正"自动画原理图/PCB"还缺什么（后续扩展建议）

当前技能输出的是**设计数值与连接关系**（足够画框图/电源树、生成选型表），但完整的原理图/PCB 绘制还需要：

1. **器件库与引脚映射**：IC/电感/电容的具体型号、引脚编号与封装（不能由模型猜测）。建议在 `assets/` 增加 `components.json` 或接入厂商器件库/KiCad 符号库。
2. **原理图图形后端**：将上述数据转为网表/脚本，例如 KiCad 的 `kicad-skip`/`kiutils`/SKIDL，或导出网表（SPICE/KiCad netlist）再用 EDA 工具打开；Mermaid/Graphviz 只适合画电源树/框图。
3. **布局约束与检查**：PCB 自动布局布线不在本技能范围；可输出布局约束数据（电容位置/优先级、回路面积、热过孔）交给 EDA/布局工具。
4. **验证闭环**：自动生成的原理图必须经 ERC/DRC、SPICE 仿真（可参考参考文档中的仿真与实测计划）与实板测试复核；脚本/模型不能替代 datasheet 核实与安规认证。

> 建议的下一步扩展方式：保持本技能脚本的 JSON 契约不变，新增一个 `scripts/export_netlist.py`（或 MCP/工具调用）读取 `power_tree.json + smps_design_*.json + loop_analysis_*.json + 器件库`，输出 Mermaid（框图）、KiCad/SKIDL（原理图草稿）与布局约束 JSON。

## 5. 回归测试

```bash
python -m unittest discover -s tests -v
```

测试覆盖：案例库检索及 4 个工程脚本的典型用例/边界用例/失败例、严格 JSON 解析（拒绝 `NaN`/`Infinity`）、`--design` 覆盖、CLI 缺参错误、YAML 输入、文档引用完整性等。
