# 板级电源与器件应用案例

核对日期为 2026-12-25。表格中的设计目标、典型数值和单点测量只对相应板卡和工况有意义。以下“迁移”均为工程复核建议。配套 JSON 为最少输入的计算演示，未列参数按脚本默认值，未复刻实际 BOM。

### BD01 宽输入 Buck · TPS54360B，8.5–60 V 转 5 V / 3.5 A

- **依据**　数据手册图 32、表 1 给出 12 V 标称输入、0.875→2.625 A 阶跃、4% 瞬态和 0.5% 纹波目标。第 24 页按 60 V、600 kHz、8.2 µH 算得 ΔIL 约 0.932 A、峰值约 3.97 A。
- **迁移**　先看最高 Vin 下的最小导通时间和跳脉冲，最低 Vin 查压差和启动。用 `assets/bd01_buck.json` 复现手册的理想电感计算，Vf 取零仅为对照。25 mV 纹波预算和 200 mV 阶跃预算需独立验收。不要把 BD02 的频响当 B 版保证值。
- **原文**　[TI TPS54360B §8.2](https://www.ti.com/lit/ds/symlink/tps54360b.pdf) · [Buck 功率级 SLVA477 §7](https://www.ti.com/lit/pdf/slva477) · [纹波波形 SLVA630A](https://www.ti.com/lit/pdf/slva630a)

### BD02 TPS54360EVM-182 · 12 V 转 5 V / 3.5 A 的环路与瞬态基准

- **依据**　官网概述写 8–60 V，用户指南表 2 列 8.5–60 V。表中 12 V、3.5 A 时带宽典型 26 kHz、相位裕度 70°。0.875→2.625 A 阶跃列 −180 mV 和 300 µs，反向列 +180 mV。
- **迁移**　优先用指南限定的工作范围并确认版次。对照表 5 BOM、测试点和 PCB，核对 C 的偏压降额、采样点及负载边沿。若按 5 V ±2% 验收，180 mV 已超过单边 100 mV。
- **原文**　[TI SLVU769B 表 2、5](https://www.ti.com/lit/pdf/slvu769) · [评估板页面](https://www.ti.com/tool/TPS54360EVM-182)

### BD03 TPS62130 · 3.7–17 V 转 3.3 V / 3 A 的负载点电源

- **依据**　EVM-505 用可调版，厂商给出 3.3 V 设置及满性能输入范围 3.7–17 V。芯片为 DCS-Control。手册图 9-1 是通用 3 A 示例。
- **迁移**　先查 FSW 设置、L 与有效 Cout 的组合表，再看轻载工作模式。不能仅凭 IC 起始输入 3 V 推断能稳定输出 3.3 V，也不要对内部控制器直接套用外补偿 Type III。
- **原文**　[TI EVM-505](https://www.ti.com/tool/TPS62130EVM-505) · [器件手册 §9.2](https://www.ti.com/lit/ds/symlink/tps62130.pdf) · [输出滤波器 SLVA463A](https://www.ti.com/lit/pdf/slva463a)

### BD04 LM5164 · 48 V 母线降压到 12 V / 1 A

- **依据**　COT 示例要求输入 15–100 V，标称 48 V 满载目标效率 92%。图 7-1 选 68 µH 电感，含反馈纹波注入网络。
- **迁移**　92% 是目标。核对母线瞬态钳位、最小导通时间、二极管仿真模式与 FB 注入幅度。改变电容介质、ESR 或布局后复查轻载和满载稳定性。
- **原文**　[TI LM5164 §7.2](https://www.ti.com/lit/ds/symlink/lm5164.pdf) · [开关电源布板 SNVA021C](https://www.ti.com/lit/pdf/snva021c)

### BD05 LM2596 固定输出 · 12 V 转 5 V / 3 A

- **依据**　手册表 9-2 按最大直流输入 12 V、5 V 稳压、最大负载 3 A 设计。器件为 150 kHz 非同步 Buck。
- **迁移**　按实际后缀选择固定或可调版。核对续流二极管峰值及平均电流、电感温升、输出 ESR 稳定区间和 PCB 散热。廉价成品板的连续能力要另测，固定输出不装通用分压。
- **原文**　[TI LM2596 §9.2.1](https://www.ti.com/lit/ds/symlink/lm2596.pdf)

### BD06 TPS61088EVM-677 · 单节电池升压到 9 V，区分开关与负载电流

- **依据**　表 1 列 25 °C、3–5 V 输入，3.3 V 输入、Io < 3 A、600 kHz 时输出典型 9 V。产品页另列 3.3 V→9 V / 3 A 效率可达 90%。10 A 描述开关电流。
- **迁移**　仅按 90% 估算，3.3 V 提供 27 W 就需要约 9.09 A 平均输入，峰值还要加半个纹波。用 `assets/bd06_boost.json` 对比 3 V 和 3.3 V，演示假设 L=1 µH、ESR=5 mΩ、有效 C=100 µF，不设虚构限流。检查电芯内阻、低压保护、连接器、热回路及 RHP 零点。
- **原文**　[TI SLVUAF2 表 1](https://www.ti.com/lit/pdf/slvuaf2) · [评估板条件](https://www.ti.com/tool/TPS61088EVM-677) · [SLVA372D 式 12–13](https://www.ti.com/lit/pdf/slva372d) · [Boost 布局](https://www.ti.com/lit/pdf/slva773) · [辐射 EMI](https://www.ti.com/lit/pdf/slva790)

### BD07 TPS63802 四开关非反相 Buck-Boost · 2.6–5 V 转 3.3 V / 2 A

- **依据**　附录 A 的效率假设在高、低输入端分别为 93% 和 85%，同一颗 1 µH 电感。Buck 区开关峰值约 2.24 A，Boost 区约 3.19 A。
- **迁移**　非反相跨压。分区初算还需检查 Vin≈Vout 的切换策略、纹波及限流定义。用最低输入估算平均源电流 3.3×2/(2.6×0.85)≈2.99 A，另留峰值余量。脚本 ibb 仅适用于反相。
- **原文**　[TI SLVA535B 附录 A.1–A.6](https://www.ti.com/lit/pdf/slva535b)

### BD08 TPS63070EVM-693 · 3.3 V 与 5 V 可切换升降压

- **依据**　评估板支持 2–16 V 输入、VSEL 选压。官网以 Vin=3.3 V、Vout=5 V 描述 2 A 工况。指南表 1 的 2 A 行另附条件，器件手册图 47–48 对比 PFM/PWM 与 PWM。
- **迁移**　不得把不同页面的上下限拼成 2 V 输入、5 V / 2 A 保证值。核对电池最低端的输出电流曲线、切档时下游绝对最大值、带载过冲和轻载噪声。
- **原文**　[TI 评估板](https://www.ti.com/tool/TPS63070EVM-693) · [SLVUAO5A 表 1](https://www.ti.com/lit/pdf/slvuao5) · [TPS63070 曲线](https://www.ti.com/lit/ds/symlink/tps63070.pdf)

### BD09 TPS65131 反相 IBB · 2.7 V 转 −10 V / 100 mA

- **依据**　应用笔记以 2.7–5.5 V、4.7 µH、1.25 MHz、Vf=0.5 V、输出 ESR=5 mΩ、纹波 10 mV 举例。最低输入表列 D≈0.795、IL≈488 mA、峰值约 671 mA、最小 Cout 约 9.6 µF。
- **迁移**　`assets/bd09_ibb.json` 复现最低输入点，显式计 Vf 后其余损耗忽略。通用脚本的分压不用于专用负反馈引脚。全范围要再查最高输入开关应力和 CCM 边界。表中例值有舍入差异。
- **原文**　[TI SLVA721A 表 2–3](https://www.ti.com/lit/pdf/slva721a) · [反相功率级 SLVA059B](https://www.ti.com/lit/pdf/slva059)

### BD10 LMZM23601 浮地反相 · 24 V 转 −12 V / 600 mA

- **依据**　应用报告第 7 页有 24 V 输入、−12 V 输出的启停、0→600 mA 瞬态及纹波图。图 1 说明模块本地 GND 接负轨，模块 VOUT 接系统地。
- **迁移**　输入与负轨幅值相加已达 36 V，需检查瞬态及绝对额定余量。使能、PG、仪器参考地和输入旁路的两端电位都改变，禁止按普通 Buck 接地照抄。
- **原文**　[TI SNVA807A §1 及第 7 页](https://www.ti.com/lit/pdf/snva807) · [SNVA856B 图 2-2](https://www.ti.com/lit/pdf/snva856)

### BD11 TPS7A2028 低噪声 LDO · 3.3 V 转 2.8 V / 200 mA

- **依据**　表 7-1 规定输入 3.1–3.6 V、环境上限 85 °C，图 7-4 示意输入输出各 1 µF。最低输入只余 300 mV 压差，最高输入负载损耗 160 mW，尚未计地电流。
- **迁移**　`assets/bd11_ldo.json` 用假设 Iq=0.01 mA、压差 200 mV、板等效热阻 100 °C/W、结温上限 125 °C 练习双端校核，不能作为器件规格。查封装、温度下的最大压差、实际 PCB 热路径、有效电容和目标频点 PSRR。
- **原文**　[TI TPS7A20 §7.2](https://www.ti.com/lit/ds/symlink/tps7a20.pdf) · [热指标 SPRA953 §1](https://www.ti.com/lit/pdf/spra953) · [Murata 直流偏压说明](https://www.murata.com/en-global/support/faqs/capacitor/ceramiccapacitor/char/0005)

### BD12 LM27762 电荷泵与双 LDO · 单节电池生成 ±3 V

- **依据**　表 7-1 为 3.3–4.2 V 输入、±3 V、10 mA 的耳放示例。输入和两路输出电容各 2.2 µF，CCP 为 4.7 µF。
- **迁移**　不要把示例电流直接换成首页最大值。按正负轨分别验证压差、飞跨电容有效值、负载不平衡、启动顺序及泵频杂散。普通 IBB 模型不覆盖电荷泵。
- **原文**　[TI LM27762 §7.2](https://www.ti.com/lit/ds/symlink/lm27762.pdf) · [LM27762EVM](https://www.ti.com/tool/LM27762EVM)

### BD13 BQ24074 单节锂电线性充电与电源路径

- **依据**　§10.2.1 的 5 V 输入示例采用约 800 mA 快充、1.3 A 输入限流、110 mA 终止门限和 6.25 小时快充计时。终止门限编程项有型号限制。
- **迁移**　参照 GH08 核对实际跳线和电阻。按系统负载优先重算可用充电电流，核对热调节、NTC 失效、无电池启动和反灌。单看充电电流不能判断是否支持边充边用，也不能替代电芯保护。
- **原文**　[TI BQ2407x §10.2](https://www.ti.com/lit/ds/symlink/bq24074.pdf)

### BD14 BQ25798 双输入 · 太阳能 MPPT、两串电池与备电

- **依据**　表 8-1 的 VBUS 为 5–20 V，光伏开路 10 V、MPP 8 V，输入与快充限值各 3 A，电池调节 8.4 V、备电 12 V。开路采样比例 81.25%，间隔 2 min，延迟 300 ms。
- **迁移**　输入与快充电流是两个限值。检查低温开路电压、遮挡恢复、采样中断、输入切换、I²C 复位与系统负载优先级，核对电芯化学体系及每串保护。不得直接替其他电池写寄存器。
- **原文**　[TI BQ25798 §8.2.1](https://www.ti.com/lit/ds/symlink/bq25798.pdf) · [BQ25798EVM](https://www.ti.com/tool/BQ25798EVM)

### BD15 TPS2121 双路 12 V 冗余切换

- **依据**　表 10-4 的 XREF 例为两路 12.1 V ±3%，负载 2.5 A、320 µF，输出要求 12 V ±5%。另一个表 10-3 使用 12 V 与 5 V 两个不同电压源。
- **迁移**　从最低实际电压扣除导通损耗和负载最低电压，剩余才是切换跌落预算。若假设断供 5 µs，单看电容项 2.5×5/320≈39 mV，另加 ESR 和切换瞬态。不要跨型号引用表中的时间。
- **原文**　[TI TPS212x §10.3–10.4](https://www.ti.com/lit/ds/symlink/tps2121.pdf) · [TPS2121EVM-023](https://www.ti.com/tool/TPS2121EVM-023)

### BD16 TPS2663 工业 24 V 输入保护 · eFuse 与掉电保持

- **依据**　表 9-1 设欠压 18 V、过压 33 V、过载 2 A、浪涌充电电流 500 mA、负载 15 W、最低工作 15 V、断电 10 ms。浪涌测试目标给出 ±500 V 和 2 Ω 源阻抗。
- **迁移**　若储能端从 24 V 放至 15 V 且恒功率取 15 W，理想 C≥2Pt/(24²−15²)≈855 µF。确认储能节点不会在 18 V 提前断开、负载功率是否已计损耗，再加容差与 ESR。复核大电容启动、热重试和安全工作区。
- **原文**　[TI TPS2663x §9.2](https://www.ti.com/lit/ds/symlink/tps2663.pdf) · [评估板](https://www.ti.com/tool/TPS26630-33EVM)

### BD17 ESP32-S3 3.3 V 供电、射频负载与复位

- **依据**　乐鑫建议单电源 3.3 V、供电能力至少 500 mA，总入口加 ESD 和至少 10 µF，数字电源脚近端 0.1 µF。3.3 V 模式的 VDD_SPI 经内部约 14 Ω 路径，需关注 Flash 压降。
- **迁移**　500 mA 是供电能力建议。量测 Wi-Fi 发射叠加外设启动时芯片脚、VDD_SPI 和 EN，检查线缆、地弹、欠压复位和 Flash/PSRAM 电压配置。GH09 为不同板卡，只借鉴电池路径。
- **原文**　[乐鑫 ESP32-S3 硬件设计指南 · 电源与上电时序](https://docs.espressif.com/projects/esp-hardware-design-guidelines/zh_CN/latest/esp32s3/schematic-checklist.html)
