# 损耗、热与磁性元件设计

本文件沉淀自 `satishgaurav/powerstage`（导通/开关/栅极/Iq 损耗、RDS(on) 温度迭代、电热求解）、
`ethz-pes/AI-mag`（电感 FEM/ANN 优化与损耗）、`hamedsargoli/Flyback-Designer` 与
`mehdi-belhaj-eea/hardware-design-kit`（flyback 变压器：匝比、气隙含边缘磁通、iGSE 磁芯损耗、Dowell 交流电阻、温升）等。

## 1. 损耗组成（以同步 buck 为例）

| 损耗项 | 公式/说明 |
|---|---|
| 高侧导通 | `I_rms² · D · R_DS(on),HS(Tj)`（含占空比考虑压降：`D_eff ≈ (Vout + Iout·(R_LS + DCR))/(Vin − Iout·(R_HS − R_LS))`） |
| 低侧导通 | `I_rms² · (1−D) · R_DS(on),LS(Tj)`（同步整流）或 `Vf·Iout·(1−D)`（二极管） |
| 开关损耗 | `≈ ½ · V_sw · I_sw · (t_r + t_f) · fsw`（含交叠；实际用厂商损耗模型/曲线） |
| 栅极驱动 | `Vin · Q_g · fsw`（栅极驱动损耗） |
| 静态功耗 | `Vin · Iq` |
| 电感 DCR 损耗 | `I_rms² · DCR` |
| 电感磁芯损耗 | Steinmetz: `P_v = k · f^α · B^β`（或 iGSE，非正弦需要修正） |
| 控制器/驱动/采样电阻 | 按 datasheet 计入；电流采样电阻 `I_rms²·R_sense` |
| 死区体二极管 | `Vf·Iout·2·t_dead·fsw`（小但高频显著） |

**RDS(on) 温度修正**（`powerstage` 做法）：
`R_DS(on)(Tj) ≈ R_DS(on),25 · [1 + α·(Tj − 25)]`，硅功率 MOSFET α ≈ 0.4–0.7%/K（缺省约 0.6%/K）；
高端与低端分别用 25 °C 典型值和热态最大值线性插值，电热迭代：
`Tj = Ta + P_IC(Tj) · RθJA`（迭代至收敛；若 `P·RθJA` 导致热失控则判 FAIL）。

## 2. 热设计

- **结温**：`Tj = Ta + Ploss · RθJA`（稳态、自然对流、特定 PCB 铜箔面积下测得）。
  - `RθJA` 强烈依赖 PCB：数据手册值通常对应 JEDEC 测试板；实际设计需要留裕量或实测。
  - 更准确：`Tj = Tc + Ploss · RθJC`（`Tc` 由散热器/PCB 实测或热仿真给出）。
- **降额判据**：`Tj ≤ Tj_max − 10 °C` PASS；接近 10 °C 内 WARN；超过 FAIL。
- **散热路径优化**：增大铜箔面积（建议 2 oz 或暴露焊盘）、热过孔阵列连到地层、散热片/导热垫、风道、避免热源聚集。
- **周围器件热耦合**：电感、二极管、限流电阻等发热器件不要紧贴温度敏感器件（晶振、基准、ADC）。
- **热测试**：热电偶（细线）或热像仪，需在稳态（温升 <1 °C/分钟）、实际外壳与风况下测量；记录环境温度、负载与输入电压。
- **电感温升**：DCR 铜损 + 磁芯损耗 → 温升；`I_rms` 应满足电感温升电流额定（常见 ΔT ≤ 40 °C），饱和电流随温度下降。

## 3. 电感磁设计要点

- 感量：`L = V·Δt/ΔI`（见 `component-sizing.md`）；考虑 DC 偏置下感量下降（≥20% 降额时需按实际感量复核纹波）。
- 饱和：`Isat` 定义为感量下降 20–30% 的直流电流；要求 `Isat ≥ I_pk × 1.3` 且覆盖限流峰值。
- 磁芯损耗：高 fsw（>500 kHz）、大 ΔB 时需计算/查厂商曲线；铁氧体适合高频，铁硅铝/铁粉芯适合大电流低损耗场景。
- 绕线交流损耗：高频下集肤深度 `δ = √(ρ/(π·f·μ0))`（铜 @100 kHz ≈ 0.21 mm）；导线直径 > 2δ 时需多股/利兹线。

## 4. 反激/隔离变压器（Flyback）设计公式

来源：`hardware-design-kit/docs/methods.md` 与 `Flyback-Designer`。

- 匝比（CCM）：`n = Np/Ns = Vin_min·D_max / [(Vout + Vf)·(1 − D_max)]`
- 占空比：`D = V_OR / (V_OR + Vin)`，`V_OR = n·(Vout + Vf)`（反射电压）
- 峰值电流：`I_pk = (I_in/D) / (1 − K_RP/2)`（`K_RP = ΔI/I_pk` 为纹波比）；`L_m = Vin_min·D/(f·ΔI)`
- DCM 边界：当谷值电流降到 0：`P_in = ½·L_m·I_pk²·f`，去磁占空比 `D2 = Vin·D/V_OR`
- 应力：MOSFET 漏极 `Vin_max + V_OR`（+漏感尖峰）；整流管 `Vout + Vin_max/n`
- RCD 钳位：`P_clamp = ½·L_lk·I_pk²·f·V_clamp/(V_clamp − V_OR)`，`R = V_clamp²/P_clamp`，`C = 1/(r·R·f)`（r 为钳位电压纹波比）
- 输出电容：`C ≥ ΔQ/ΔV_C`，`ESR ≤ ΔV_ESR/(n·I_pk)`；CCM 中 `ΔQ = Iout·D·T` 近似
- 变压器匝数：`N_p ≥ L_m·I_pk/(B_max·A_e)`；气隙（含 McLyman 边缘磁通因子 `F`）：
  `L = F·μ0·N²·A_e/(l_g + l_e/μ_r)`，`F = 1 + (l_g/√A_e)·ln(2b_w/l_g)`，迭代求解 `l_g`
- 磁通：`B_pk = L_m·I_pk/(N_p·A_e)`，`ΔB = L_m·ΔI/(N_p·A_e)`；`B_real` 需 < `B_sat`（铁氧体 100 °C 约 0.3–0.4 T，留余量）
- 磁芯损耗（iGSE）：`P_v = k_i·ΔB^β·f^α·[D^(1−α) + (1−D)^(1−α)]`；`k_i` 由厂商 Steinmetz 参数换算
- 窗口填充：`K_u = A_cu/A_w`（典型 ≤ 0.3–0.4）；绕组交流电阻用 Dowell 公式按谐波叠加；副边/原边不共导时需计入空闲绕组涡流损耗
- 温升（McLyman 自然对流）：`ΔT ≈ 450·(P/A_t)^0.826`，`A_t ≈ 41.3·√A_p`（cm²/cm⁴ 单位）
- 辅助绕组、充电器模式（burst、假负载）等见 `Flyback-Designer` 项目

## 5. 电感/变压器设计检查清单

- [ ] 感量满足纹波与 DCM/CCM 模式要求，偏置/温度下降额已考虑
- [ ] Isat ≥ Ipk×1.3；温升电流 ≥ Irms；绕组/磁芯损耗计入效率和热
- [ ] 磁芯 ΔB/B_pk 留饱和余量（高温下 Bsat 下降）
- [ ] 漏感与钳位网络能量、MOSFET/二极管电压应力留 ≥ 20–30% 余量
- [ ] 隔离/绝缘（安规距离、三层绝缘线、骨架挡墙）符合认证要求
- [ ] 尖峰/振铃（RCD/RC 吸收、驱动电阻）已评估并预留调试位
- [ ] 热耦合与封装/散热路径已评估

## 模型边界

- 损耗模型是简化模型；开关损耗强烈依赖栅极电阻、驱动电流、Vds/I 波形与寄生参数，需 datasheet 曲线或实测校准。
- RθJA 是特定测试板条件下的值，实际温升需热仿真/实测。
- 磁性元件模型为解析近似，边缘磁通、绕组交流电阻与温升公式误差可达数十%，最终需打样实测/厂商工具验证。
