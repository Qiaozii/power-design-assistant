# 功率级元件计算（Buck / Boost / IBB / LDO）

公式与检查逻辑提炼自 `satishgaurav/powerstage`（steady-state sizing/checks/losses）、
`fangteng0505/buck-design-lab`（CCM/DCM 边界、纹波分解）、`srinikethpr/buck-converter`（LC 谐振与 Q）、
`mehdi-belhaj-eea/hardware-design-kit`（分压/测量误差预算）、`nightswimmer/TPS54360B-Calculator`（datasheet 方程选型）。
脚本实现见 `scripts/smps_design.py`。

## 1. 通用符号

- `Vin`：输入电压（典型/最坏分别计算）；`Vout`：输出电压幅值；`Iout`：负载电流
- `fsw`：开关频率；`D`：占空比；`L`：电感；`ΔIL`：电感电流峰峰值纹波
- `η`：Boost/IBB 的剩余效率估计，默认 0.9。若给整机效率且已含二极管损耗，Vf 置零。下式 Vo 为正幅值。

## 2. 稳态公式（CCM）

### 2.1 Buck（同步整流）

| 量 | 公式 |
|---|---|
| 占空比 | `D = Vout / Vin`（非同步含二极管压降：`D = (Vout + Vf)/(Vin + Vf)`） |
| 电感平均电流 | `I_L = Iout` |
| 电感纹波 | `ΔIL = (Vin − Vout) · D / (L · fsw)` |
| 峰值/谷值电流 | `I_pk = I_L + ΔIL/2`；`I_valley = I_L − ΔIL/2` |
| 电感有效值 | `I_rms = sqrt(I_L² + ΔIL²/12)` |
| DCM 临界负载 | `I_out,crit = ΔIL / 2` |
| 开关/整流有效值 | 高端 `I_rms·√D`，低端 `I_rms·√(1−D)` |
| 输入电容 RMS | `I_cin,rms = √[Iout²·D(1−D)+D·ΔIL²/12]` |
| 输出电容 RMS | `I_cout,rms = ΔIL / √12` |
| 开关应力 | `V_ds ≈ Vin + Vf`（振铃另加余量） |
| 输出纹波 | `ΔVpp ≈ ΔIL/(8·fsw·C) + ΔIL·ESR`（两项峰值不同时，工程上按幅值相加偏保守） |

### 2.2 Boost（同步整流）

| 量 | 公式 |
|---|---|
| 占空比 | `D = 1 − Vin·η / (Vout+Vf)`（η=1 且 Vf=0 时为理想变换比） |
| 电感平均电流 | `I_L = Iout / (1−D)` |
| 电感纹波 | `ΔIL = Vin · D / (L · fsw)` |
| 输入电容 RMS | `I_cin,rms ≈ ΔIL / √12`（电感在输入侧连续） |
| 输出电容 RMS | `I_cout,rms = √[Iout²·D/(1−D)+(1−D)·ΔIL²/12]` |
| DCM 临界输出电流 | `I_out,crit = (ΔIL/2)·(1−D)` |
| 开关应力 | `V_ds = Vout`（同步 FET）/ 二极管反向 `Vout` |
| 输出纹波 | `ΔVpp ≈ Q/C + Ipk·ESR` |
| 右半平面零点 | `f_RHP = R_L·(1−D)²/(2π·L)`（环路穿越频率须远低于此） |

### 2.3 反相 Buck-Boost（IBB，Vout 取幅值）

| 量 | 公式 |
|---|---|
| 占空比 | `D = (Vout+Vf) / (Vin·η + Vout+Vf)`（理想 `Vout/(Vin+Vout)`） |
| 电感平均电流 | `I_L = Iout/(1−D)` |
| 电感纹波 | `ΔIL = Vin · D / (L · fsw)` |
| 输入电容 RMS | `I_cin,rms = √[I_L²·D(1−D)+D·ΔIL²/12]` |
| 输出电容 RMS | `I_cout,rms = √[Iout²·D/(1−D)+(1−D)·ΔIL²/12]` |
| 开关/整流应力 | `V_ds ≈ Vin + Vout + Vf` |
| 右半平面零点 | `f_RHP = R_L·(1−D)²/(2π·D·L)` |

脉冲支路的 RMS 按均方减直流分量平方计算，保留三角纹波项。Boost 与 IBB 在换流时输出支路跳变约为 Ipk，取 ESR·Ipk。常用 Q=Iout·D/fsw。若谷值低于 Iout，关断末段还要补计缺口 (1−D)·(Iout−Ivalley)²/(2·ΔIL·fsw)。进入 DCM 后此式不再可靠。核对 [SLVA372D 式 12–13](https://www.ti.com/lit/pdf/slva372d)、[SLVA721A 表 3](https://www.ti.com/lit/pdf/slva721a) 与 [BD09](board-designs.md)。

### 2.4 LDO

| 量 | 公式 |
|---|---|
| 功耗 | `Ploss = (Vin − Vout)·Iout + Vin·Iq` |
| 效率 | `η = Vout·Iout / [Vin·(Iout+Iq)]`（标称输入） |
| 结温 | `Tj = Ta + Ploss·RθJA` |
| 压差条件 | `Vin_min − Vout ≥ Vdropout + 余量`（余量随负载电流变化，查 datasheet 曲线） |
| 热限制最大电流 | `Iout,max_thermal ≈ max(0,[(Tj_max − Ta)/RθJA − Vin_max·Iq]/(Vin_max−Vout))` |

## 3. 电感选型规则

1. **纹波比**：先选 `r = ΔIL / Iout`（buck）或 `ΔIL / I_L`（boost/IBB），推荐 0.2–0.4。
   - `L_req = (Vin−Vout)·D/(r·Iout·fsw)`（buck）
   - `L_req = Vin·D/(r·I_L·fsw)`（boost/IBB）
2. **饱和电流 Isat**：`Isat ≥ I_peak × 1.3`（脚本预警下界为 1.15×，属于可调整的经验值，且要覆盖软启动/短路限流峰值）。
3. **温升电流 Irms**：`I_rms` 下温升 ≤ 40 °C（或按厂商额定），DCR 损耗 `I_rms²·DCR` 计入效率与热。
4. **磁芯损耗**：高频（>500 kHz）或大纹波时需评估磁芯损耗与交流电阻（集肤/邻近效应），必要时选低损耗磁材或利兹线。
5. **屏蔽与 EMI**：屏蔽电感降低辐射；饱和曲线在高温下下降（查厂商 Isat vs 温度曲线）。

## 4. 电容选型规则

1. **容值有效性**：MLCC 直流偏压 + 温度 + 老化会显著降低有效容值（X5R/X7R 在额定电压下可能损失 30%–70%）。计算必须用有效容值 `C_eff = C_nom × (1 − 降额)`，最好使用厂商 DC bias 曲线。
2. **ESR/ESL**：Buck 纹波取 ΔIL·ESR，Boost/IBB 取 Ipk·ESR，负载阶跃取 ΔIstep·ESR；高频去耦看 ESL+安装电感。
3. **纹波电流与温升**：按 RMS 电流选电容（`I_cout,rms`、`I_cin,rms`），不要只看容值。
4. **耐压降额**：建议工作电压 ≤ 50%–70% 额定电压（高压/高可靠场景降额更多）。
5. **输入电容**：需吸收开关脉动电流，靠近输入端放置，减小输入回路寄生电感（热回路）。
6. **输出电容纹波预算**：给定 `ΔV_budget` 和 ESR：
   - buck：`C_req ≥ ΔIL / (8·fsw·(ΔV_budget − ΔIL·ESR))`
   - boost/IBB：`C_req ≥ Q / (ΔV_budget − Ipk·ESR)`
   - 若适用的 ESR 项 ≥ ΔV_budget：ESR 项已超预算 → 必须换更低 ESR 电容/多颗并联/加去耦。
7. **环路稳定性**：输出电容的 ESR 形成零点（`f_esr = 1/(2π·ESR·C)`），对环路相位有贡献；使用陶瓷电容（极低 ESR）时 Type III/电流模式补偿要按 ESR≈1–10 mΩ 计算，避免高频增益过大。

## 5. 瞬态负载阶跃估算

负载阶跃 `ΔI_step` 时，输出跌落由三部分组成：

1. **ESR 跳变**：`ΔV_ESR = ΔI_step · ESR`
2. **环路响应前电荷亏损**：一阶带宽近似 `ΔV_charge ≈ ΔI_step / (2π·fc·C_eff)`
3. **电感电流斜率限制**（buck CCM，加负载方向，理想同步续流卸载时 t≈L·ΔIstep/Vout，另验过冲）：电流建立时间 `t_slew ≈ L·ΔI_step/(Vin−Vout)`，电荷 `Q_slew ≈ ½·ΔI_step·t_slew`，`ΔV_slew ≈ Q_slew/C_eff`

工程估算：`ΔV_droop ≈ max(ΔV_charge, ΔV_slew) + ΔV_ESR`（两种近似取较大者，未包含控制延迟和 ESL，并非严格上界）。若要求更严谨，使用 `scripts/loop_analysis.py` 的闭环输出阻抗或 SPICE 时域仿真复核。

## 6. 反馈分压与输出精度

- 分压关系：`Vout = Vref·(1 + R_top/R_bot)` ⇒ `R_top = R_bot·(Vout/Vref − 1)`。
- 建议 `R_bot` 取 10 kΩ 量级（权衡静态功耗与噪声）；高阻值需考虑 FB 漏电流/噪声。
- 最坏输出误差 = 基准容差 + 分压电阻容差 + 温漂 + 线性调整率 + 负载调整率 + 纹波；分压最坏误差 `≈ 2·(1−k)·t`（`k = Vref/Vout`，`t` 为电阻容差，源自 `hardware-design-kit`）。
- 前馈电容 `C_ff` 跨接在 `R_top` 上：引入零点/相位超前，改善瞬态；典型几十 pF~nF，需按环路计算（`loop_analysis.py` 未包含时，可在仿真中加入并验证）。
- 标准阻值建议：脚本内置 E24/E96 取整（`Rtop` 取最近 E96；电感/输出电容按需求向上取 E24 标准值以保证满足目标），报告"推荐值 + 实际 Vout + 误差%"。

## 7. 完整算例（Buck 12 V → 5 V / 2 A / 500 kHz）

假设：η=0.92（输入电流另行给出时用 η=1）、`r=0.3`、`ΔV_budget=50 mV`、`ESR=10 mΩ`、`L=10 µH`、`C=47 µF`。

| 量 | 计算 | 结果 |
|---|---|---|
| D | 5/12 | 0.4167 |
| ΔIL（L=10 µH） | 5·0.5833/(10e−6·500e3) | 0.583 A（r=0.29） |
| I_pk / I_rms | 2+0.292 / sqrt(2²+0.583²/12) | 2.29 A / 2.007 A |
| Isat 需求 | 2.29×1.3 | ≥ 2.98 A（建议选 4–5 A 档） |
| Cout 纹波 | 0.583/(8·500k·47e−6) + 0.583·0.01 | 3.1 mV + 5.83 mV ≈ 8.9 mV（满足 50 mV） |
| Cin RMS | √[4·D(1−D)+D·ΔIL²/12] | 0.992 A（选 ≥2 A RMS 电容组） |
| 瞬态（ΔI=1 A, fc=50 kHz） | 0.01 + 1/(2π·50k·47e−6) | 10 mV + 67.7 mV ≈ 78 mV（若预算 50 mV → 需增 Cout/降 ESR/提 fc） |
| 反馈（Vref=0.8, Rbot=10k） | Rtop=10k·(5/0.8−1) | 52.5 kΩ（E96: 52.3 kΩ → 4.984 V，−0.3%） |

> 以上仅为演示公式；实际设计以脚本输出与器件 datasheet 为准。

## 输入窗口复核

同一套元件检查 Vin 最低、标称、最高。ton=D/fsw，toff=(1−D)/fsw，与器件对应时间的最坏规格比较。Buck 输入电容 RMS 可能在中间更大，另测 D≈0.5。Boost 的最大纹波也可能在中间，另测 Vin≈(Vo+Vf)/(2η)。三点扫描不等于覆盖全部极值。正常峰值要低于保证的最小峰值限流，高温 Isat 则应覆盖最大故障电流及延迟过冲。谷值、平均和折返限流需按对应时序换算。

## 模型边界

- 忽略开关损耗、死区、寄生振铃、二极管反向恢复、电感非线性与磁饱和引起的感量下降。
- 瞬态估算是一阶近似，不含控制模式细节；最终以 `loop_analysis.py` + 开关级仿真（SPICE）或实测为准。
- DCM 模式下公式失效：若轻载 `Iout < I_out,crit`，需按 DCM/FPWM 模式另外计算，脚本会给出提示。
