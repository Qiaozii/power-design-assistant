# 拓扑选择与稳压器选型

本文件沉淀自 `satishgaurav/powerstage`（buck/boost/IBB、控制模式、器件 preset）、
`mehdi-belhaj-eea/hardware-design-kit`（flyback、保护）、`hamedsargoli/Flyback-Designer`（flyback 磁设计）、
`kosokno/LTspicePowerSim`（补偿与拓扑示例）、`nightswimmer/TPS54360B-Calculator`（按 datasheet 方程选型）等项目。

## 1. 拓扑决策树

```text
需要隔离？
├─ 是 → 功率 < ~100W：Flyback（反激）；更大功率/高效率：Forward / LLC / PSFB
└─ 否
   ├─ Vin 范围与 Vout 关系？
   │  ├─ Vin_min > Vout + dropout（始终降压）
   │  │   ├─ 压差小/电流小/低噪声 → LDO；否则 → Buck（同步整流）
   │  ├─ Vin_max < Vout（始终升压） → Boost
   │  ├─ Vin 跨越 Vout（电池/多输入） → Buck-Boost（4-switch）/ SEPIC
   │  ├─ 需要负压 → 反相 Buck-Boost（IBB）；或 Cuk/电荷泵（小电流）
   │  └─ 只需通断 → Load Switch / eFuse
   └─ 电池充电 → Charger（线性/开关，CC-CV）
```

### 拓扑对比

| 拓扑 | Vout 与 Vin 关系 | 典型效率 | 输出纹波 | 控制复杂度 | 适用 |
|---|---|---|---|---|---|
| Buck（同步） | Vout < Vin | 高（90–96%） | 低 | 中（电压/峰值电流/迟滞） | 最常见的降压轨 |
| Boost（同步） | Vout > Vin | 中高（85–93%） | 中高（输出电流脉动） | 中；有 RHP 零点 | 电池升压、背光、12 V 升压 |
| Buck-Boost 4 开关 | Vout 可高于/低于 Vin | 中高（85–92%） | 中 | 较高 | 电池供电（3.3 V/5 V 系统） |
| 反相 Buck-Boost（IBB） | Vout 为负 | 中（80–90%） | 中 | 中；有 RHP 零点 | 运放/ADC 负电源 |
| SEPIC | Vout 可高/可低 | 中（80–88%） | 中 | 较高 | 输入跨越输出、需低输入纹波 |
| Flyback | 隔离，可多路输出 | 中（80–88%） | 中高 | 中；变压器设计关键 | 离线/隔离/辅助电源 |
| LDO | Vout < Vin − dropout | 低（≈Vout/Vin） | 极低 | 低 | 低噪声模拟、小电流、低功耗待机 |
| 电荷泵 | 倍压/反相/分压 | 中 | 中 | 低 | 小电流（<100 mA）偏置 |

### LDO vs Buck 的取舍

- LDO 优势：无开关纹波、无电感、瞬态快、外围少、EMI 低、成本低。
- LDO 代价：功耗 `P = (Vin − Vout) × Iout + Vin × Iq`，效率 ≈ `Vout / Vin`。
- 判据：压差 `Vin − Vout` 大或电流 `Iout` 大时，先算 LDO 功耗与温升；一般 `Ploss > 0.3–0.5 W` 就要认真评估散热或改用 Buck。
- LDO 必须检查：压差 dropout（Vin_min − Vout ≥ dropout + 余量）、使能/软启动、PSRR 与噪声、输出电容 ESR 稳定区间（很多 LDO 要求特定 ESR 范围或陶瓷电容电容值范围）、IN/OUT 反灌保护。

## 2. 稳压器 IC 选型参数清单

对每个候选器件的 datasheet 逐项核对并记录：

| 类别 | 参数 | 要点 |
|---|---|---|
| 输入 | Vin_min / Vin_max / 绝对最大值 | 留出瞬态与浪涌余量（如 1.2×） |
| 输出 | Vout 范围、可调/固定、Vref、反馈精度 | 反馈分压精度与温漂计入输出容差 |
| 电流 | Iout_max、开关限流 I_LIM、谷值/峰值限流 | 峰值电流需 < 限流阈值 − 纹波半幅；短路行为 |
| 控制模式 | 峰值电流模式 / 电压模式 / 迟滞 / COT / 内部补偿 | 决定补偿方式与动态响应 |
| 补偿 | 内部固定 / 外部 Type II/III / 可调 | 内部补偿受限于 L-C 组合范围（datasheet 给出推荐 L/C 范围） |
| 开关频率 | fsw、可同步、展频 | 高 fsw 减小 L/C 但增加开关损耗与 EMI |
| 轻载效率 | Iq、PFM/PWM 切换、Dropout/100% 模式 | 电池/待机场景关键 |
| 保护 | UVLO、OVP、OCP、SCP、OTP | 保护行为与恢复方式（打嗝/锁死） |
| 特性 | PG、EN、软启动、电源良好延时、时钟输出 | 时序相关 |
| 封装热 | 封装、RθJA、RθJC、引脚 | 小封装热阻高；核对计算结温 |
| 系统 | EMI（展频/斜率控制）、栅极驱动、外围数量、BOM 成本、供货 | 量产可行性 |

### 候选器件对比表模板

| 型号 | 厂商 | 拓扑/控制 | Vin 范围 | Iout | fsw | 补偿 | Iq | 封装/RθJA | 保护 | 参考单价 | 结论 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A | | | | | | | | | | | 候选 |
| B | | | | | | | | | | | 候选 |

**注意**：表中任何数值必须来自 datasheet 或官方设计工具，未核实写"待核实"。不要凭记忆编造型号参数。

## 3. 控制模式要点

- **峰值电流模式（PCM）**：电感电流内环 → 双极/单极点功率级近似，补偿常见为 Type II；需要斜坡补偿（D > 50% 时）；占空比 > 50% 的 boost/flyback 有次谐波振荡风险。
- **电压模式（VM）**：LC 双极点（-180° 相移）需要 Type III 补偿提供相位提升；对输入电压前馈（line feed-forward）可改善线性调整率。
- **COT / 迟滞 / DCS-Control**：无需外部补偿、瞬态快，但对输出电容 ESR/容值/纹波有要求（需按 datasheet 的 C_out/ESR 范围选）。
- **内部补偿器件**：必须遵守 datasheet 推荐的 L 与 Cout 范围；若改动超出范围，环路稳定性不再受保证，需要使用数据手册给的补偿网络或改用外部补偿型号。

## 4. 多相/并联与均流

- 大电流核心轨（>20–30 A）优先多相 buck：降低输入/输出纹波、分摊热、改善瞬态。
- 并联需均流机制（主从、平均电流、下垂 droop 均流）；避免简单直接并联（负温度系数器件易抢流）。
- 相数选择：`N = ceil(Iout_peak / I_phase_max)`，并留 ≥ 20% 余量；检查每相电感饱和和开关热。

## 5. 选用检查清单

- [ ] 拓扑匹配输入/输出关系，无"勉强工作"（如 boost 在 Vin ≈ Vout 附近、LDO 压差不足）
- [ ] Vin 绝对最大值覆盖输入瞬态（浪涌、热插拔、感性负载断开）
- [ ] 限流点与最大负载 + 容差 + 纹波匹配，且小于电感 Isat
- [ ] fsw 与 EMI 频段、效率、电感尺寸折中已评估
- [ ] 轻载/待机 Iq 与工作模式满足待机功耗指标
- [ ] 补偿方式与 L/C 取值匹配（内部补偿器件遵守推荐范围）
- [ ] 封装热阻与计算 Tj 留 ≥ 10 °C 余量，散热路径明确
- [ ] 使能门限、PG 阈值、软启动时间与上电时序兼容
- [ ] 保护功能完整（UVLO/OCP/OVP/OTP），故障行为可接受
- [ ] 供货、价格、封装可制造性（DFM）与替代料

## 参考来源

- `satishgaurav/powerstage`：buck/boost/IBB 预设与各控制方案（PCM、内部补偿、DCS-Control）建模
- `hamedsargoli/Flyback-Designer`：flyback 模式（CCM/DCM）、磁芯库与安全校验
- `kosokno/LTspicePowerSim`：Type-II/III、PCM、LLC、PSFB 示例电路
- `nightswimmer/TPS54360B-Calculator`：按 datasheet 方程号逐项选型
