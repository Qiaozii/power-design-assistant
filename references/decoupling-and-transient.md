# 去耦网络、目标阻抗与负载阶跃（Droop）分析

本文件沉淀自 `gerhardmalberg/pcb-pi-lab`（DC/AC PDN、负载瞬态、电热耦合）、
`harsh-hw-dev/Power-Distribution-Network-Analyzer-using-Altium`（目标阻抗、去耦优化、PDN 压降）、
`satishgaurav/powerstage`（闭环输出阻抗与负载阶跃卷积）、`mehdi-belhaj-eea/hardware-design-kit`（hold-up 与阻尼）
等项目的学习。脚本：`scripts/pdn_decoupling.py`。

## 1. 基本概念

- **PDN（Power Distribution Network）**：从 VRM/稳压器经 PCB 平面/走线到芯片封装/片上去耦电容的完整供电网络。
- **目标阻抗**：`Z_target = ΔV_allowed / ΔI_step`。例如 0.9 V 轨 ±3% = 27 mV 允许跌落、负载阶跃 1 A → `Z_target = 27 mΩ`。
  工程上建议再留 3–6 dB 余量（即按 `0.5–0.7 × Z_target` 设计）。
- **频域**：理想 PDN 阻抗在全频段低于 `Z_target`；实际上由不同层级电容分段"接力"：
  - 低频（< 几 kHz）：VRM 控制环路（输出阻抗 ≈ 闭环输出阻抗）
  - 中频（kHz–MHz）：bulk 电容 + 大容值 MLCC
  - 高频（MHz–数百 MHz）：小封装 MLCC、LPCC/硅电容
  - 更高频：封装电容、片上去耦（on-die）
- **时域**：负载阶跃时的电压偏差由各频段阻抗与电流压摆率决定，表现为 ESR/ESL 阶跃、电荷亏损下垂、LC/反谐振振铃。

## 2. 电容模型

单颗电容：`Z_cap(s) = ESR + s·(ESL + L_mount) + 1/(s·C_eff)`

- `C_eff = C_nom × (1 − derate)`：直流偏压 + 温度 + 老化降额（以厂商 DC bias 曲线为准）
- `ESL`：器件自身等效串联电感（与封装尺寸相关：0201 < 0402 < 0603 < 0805）
- `L_mount`：安装回路电感（过孔、焊盘、走线；约 0.2–1.5 nH，取决于过孔数量/位置）
- 自谐振频率：`SRF = 1/(2π·√(L_eff·C_eff))`；低于 SRF 容性，高于 SRF 感性
- N 颗同型号并联：`Z_group = Z_cap / N`

## 3. PDN 网络阻抗

把 VRM 与各组电容并联：

```
Y_PDN(s) = 1/Z_VRM(s) + Σ_k 1/Z_group,k(s)
Z_PDN(s) = 1 / Y_PDN(s)
```

- VRM 近似：`Z_VRM(s) = R_vrm + s·L_vrm`（或按实测/厂商闭环输出阻抗曲线）；低频段 `Z_VRM ≈ R_vrm`（可低至 mΩ 级）。脚本还支持可选 `vrm.bw_khz`：低于带宽时感性项按 `f/(f+bw)` 衰减，近似 VRM 闭环对低频输出阻抗的抑制（不填则按纯 `R + sL` 处理）。
- 组内电容含 ESR/ESL/mount；不同容值组之间因 SRF 不同会形成**反谐振峰**（高阻抗峰）：例如 bulk 电容感性段与 MLCC 容性段并联处，峰值频率 `f_anti ≈ 1/(2π·√(L_bulk·C_mlcc_eff))`，峰值高度由 ESR/阻尼决定。
- 检查频段：`[f_min, f_max]`，通常关注 1 kHz–100 MHz（高速轨可到数百 MHz）；重点看 `max|Z_PDN| ≤ Z_target` 及峰值频率。

### 脚本模型

`scripts/pdn_decoupling.py` 计算：

1. 对数频率扫描的 `|Z_PDN(f)|`，输出峰值、峰值频率、是否 ≤ Z_target；
2. 局部峰值识别（反谐振/谐振峰），列出超出目标阻抗的频点；
3. 负载阶跃时域响应：对 `Z_PDN(j2πf)` 做均匀频域采样 → 逆 FFT 得阻抗冲激响应 → 累积得单位阶跃响应 → 乘 `ΔI_step` 得电压跌落曲线，报告最大 Droop、过冲、峰值时间、振铃频率与稳态压降；支持有限上升时间折中说明（模型为理想阶跃）；
4. `--suggest`：贪心增补候选电容（从 `candidates` 中每次加 1 颗并重算；候选可用 `max_add` 限制最多追加颗数，`suggest_max_steps` 限制总步数），当 max|Z| ≤ 0.9×Z_target 时停止；输出"添加型号/数量 + 增补前后对比"，并在 JSON 的 `suggestions.after` 中给出增补后的 `z_max_ohm / v_peak_droop_mv / overall / checks`（`overall` 仅代表原始配置，增补后结论看 `suggestions.after.overall`）。

## 4. 去耦网络设计步骤

1. **列负载谱**：`ΔI_step`、`di/dt`（压摆率）、最大/平均负载、允许纹波与瞬态预算 → 算 `Z_target`。
2. **统计现有电容**（按型号分组：C、ESR、ESL、mount、derate、数量），确认有效容值。
3. **跑阻抗扫描**：找出哪些频段/峰超标（低频不够 → bulk/VRM；中频峰 → 补中间容值或阻尼；高频 → 小封装/降低 mount 电感）。
4. **重构方案**（按优先级）：
   - 增加有效容值（考虑偏压降额，选更高额定电压/更大封装/更多颗数）
   - 错开容值阶梯（decade 混合：如 100 µF bulk + 22 µF + 4.7 µF + 1 µF + 100 nF），避免相邻容值相同导致谐振叠加
   - 降低 ESR 与安装电感：多过孔（每颗 2 个以上过孔）、0201/0402 小封装、紧贴电源/地引脚、缩短回路
   - 阻尼反谐振：对 bulk 电解/钽/聚合物电容串/并适当 ESR（如 0.1–1 Ω）或 RC 阻尼支路
   - 铁氧体磁珠：仅用于隔噪，注意磁珠与去耦的谐振峰，需重新扫描
   - 加平面电容/PCB 叠层优化（电源-地平面对减小高频回路电感）
5. **复验**：`--suggest` 结果作为候选，回到完整设计重新跑阻抗与 Droop，并进入环路/瞬态仿真或实测。
6. **布局检查**：去耦按电流路径从远到近，小封装靠近引脚，过孔与焊盘减小 anti-pad；避免长引线/过孔到内层。

## 5. 负载阶跃 Droop 的物理分解

阶跃电流 `ΔI`、上升时间 `t_r` 时：

1. **ESR/ESL 瞬时压降**：`ΔV_esr ≈ ΔI·ESR_loop`，`ΔV_esl ≈ L_loop·(ΔI/t_r)`
2. **电荷亏损**：VRM/电感来不及响应的时间 `t_resp` 内，去耦电容提供电荷 `Q = ΔI·t_resp` → `ΔV ≈ Q/C_eff`（近似）
3. **控制环路响应**：一阶近似 `ΔV ≈ ΔI/(2π·fc·C_eff)`（见 `smps_design.py` / `loop_analysis.py`）
4. **反谐振放大**：若负载阶跃频率成分落在 PDN 反谐振峰附近，会产生明显振铃/较长恢复时间
5. **电感饱和/限流**：非线性，SPICE/实测才能覆盖

> 判据：最大偏差（含下冲/过冲）在芯片允许的瞬态电压窗口内（如 ±3%/±5% Vout），且恢复时间满足时序要求。

## 6. 高频/高速轨（SoC/FPGA/SerDes）补充

- 负载阶跃可达数十 A、di/dt 可达 A/ns 级；需要封装/片上去耦与 PCB 协同设计。
- 同/近封装电容、低电感过孔阵列、电源平面完整（避免分割穿过）。
- 差分/纹波测量用短接地弹簧、20 MHz 带宽限制测电源纹波；高速瞬态用宽带探头。
- 远端/差分探测（Kelvin sense）用于验证负载端电压而非稳压器输出端。
- 若芯片手册给出目标阻抗曲线或去耦推荐表，优先遵循芯片厂商（Intel/AMD/Xilinx/Qualcomm 等）的 PDN 规范与设计指南。

## 7. 模型边界

- 阻抗模型是一维/集总参数模型，未包含 PCB 平面传播（2D/3D 场解）、过孔回路细节、封装模型与芯片内部去耦；高频段需 3D 电磁仿真或厂商模型（如 `pcb-pi-lab` 用 Gmsh+Elmer+ngspice 做场-电路联合仿真）。
- FFT 阶跃响应假设理想电流阶跃与线性时不变；实际阶跃上升时间、稳压器限流与负载斜率会改变结果。
- 去耦建议为工程贪心算法，最终方案需结合布局面积、成本与厂商参考设计确认。
