# GitHub 电源硬件、数字控制与仿真案例

按问题找案例，先对比工况，再沿原理图的网名追到 PCB。每个项目内的链接均固定到同一提交。核对日期为 2026-12-25。文中的实测值来自项目作者，未独立复测。迁移核对项是给新设计的建议。复制或修改硬件文件前请查原许可、署名和分发要求。

- 单路变换、跨压与多相设计见 GH01、GH02、GH03、GH13。
- 边充边用、双路切换、USB PD 和 PoE 见 GH04 至 GH07、GH12。
- 太阳能、锂电池和多串保护见 GH08 至 GH11。
- 可调电源与台架验证见 GH07、GH11、GH13、GH14。GH07 是未打样设计，GH11 展示了如何区分实测与外推。

- USB-C 取电、锂电和低功耗见 GH15–GH20。数字控制与仿真见 GH21、GH22。

### GH01 STM32F4 板载 Buck 降压与模拟去耦 · MP2359

- 工况与证据｜教学板 REV2 的输入标为 12 V，MP2359DJ-LF-Z 输出 3.3 V。图上有 F1（250 mA）、Q1（AO3401A）、FB1 和输入电容 C1，PCB 可追踪 `BUCK_IN`、`BUCK_SW`、`+3V3` 与 `+3.3VA`。
- 迁移核对｜先把 3.3 V 负载功率折算成最低输入电压时的输入电流，再校验 F1 的时间电流曲线及启动浪涌。分别检查 C1、U1、续流二极管 D2 的高频回路面积和模拟参考地回流。F1 标值不能直接当作 3.3 V 负载限值。
- 原始资料｜[pms67/STM32F4-Reference-PCB](https://github.com/pms67/STM32F4-Reference-PCB/tree/e0d1d8de53d43a6b82d834afdee54867cc44e89b) · [原理图](https://github.com/pms67/STM32F4-Reference-PCB/blob/e0d1d8de53d43a6b82d834afdee54867cc44e89b/STM32F4_REV2.sch) · [PCB](https://github.com/pms67/STM32F4-Reference-PCB/blob/e0d1d8de53d43a6b82d834afdee54867cc44e89b/STM32F4_REV2.kicad_pcb) · [MIT](https://github.com/pms67/STM32F4-Reference-PCB/blob/e0d1d8de53d43a6b82d834afdee54867cc44e89b/LICENSE)

### GH02 单节电池升压 Boost · TPS61023 的低压降额

- 工况与证据｜作者报告在约 5 V 输出下，2 V、3 V 和 3.5 V 输入对应最大输出约 0.3 A、0.8 A 和 1.1 A。另一个测试点是 3.7 V / 1.8 A 输入、5.2 V / 1 A 输出，按端口功率复算效率约 78%。原图 L1 为 1 µH，反馈上臂 R2 为 732 kΩ、下臂 R3 为 100 kΩ，PCB 有 `SW` 和 `FB` 网络。
- 迁移核对｜若目标是 3 V 升至 5 V / 1 A，这块板的测试数据不足以支持该目标。按电池内阻、连接器和走线压降求芯片引脚处最低输入电压，分开查冷启动、运行限流和热稳态。按实际反馈阻值及芯片基准复核电压，注意作者对 5 V 和 5.2 V 的不同表述。
- 原始资料｜[adafruit/Adafruit-TPS61023-PCB](https://github.com/adafruit/Adafruit-TPS61023-PCB/tree/82b5a33a1900a5c13849029bc84e7856a44086e0) · [原理图](https://github.com/adafruit/Adafruit-TPS61023-PCB/blob/82b5a33a1900a5c13849029bc84e7856a44086e0/Adafruit%20TPS61023.sch) · [PCB](https://github.com/adafruit/Adafruit-TPS61023-PCB/blob/82b5a33a1900a5c13849029bc84e7856a44086e0/Adafruit%20TPS61023.brd) · [CC BY-SA 3.0](https://github.com/adafruit/Adafruit-TPS61023-PCB/blob/82b5a33a1900a5c13849029bc84e7856a44086e0/license.txt)

### GH03 单节锂电充电、保护与非反相 Buck-Boost · TPS63020

- 工况与证据｜项目面向 3.3 V 或 5 V 供电。MCP73831 负责充电，DW01A 和 FS8205A 控制电池负端，TPS63020DSJR 负责升降压。作者在 Notes 中说明，VBUS 为高时 Q2 的通路受限。
- 迁移核对｜分别画出 USB 插入、拔出、电池耗尽、保护切断时的电流路径，检查 `-BATT` 与 GND 是否被外部连接短接。要求边充边用时，先验证系统负载与终止充电的相互影响，并对照 GH04。输入跨越输出时要核对升降压切换区，不能套反相 IBB 公式。
- 原始资料｜[tor1kk/bms-buck-boost](https://github.com/tor1kk/bms-buck-boost/tree/a1d7e0da24c8015752a5501ac164d43b3e7c72e0) · [原理图](https://github.com/tor1kk/bms-buck-boost/blob/a1d7e0da24c8015752a5501ac164d43b3e7c72e0/BMS_Buck-Boost.kicad_sch) · [PCB](https://github.com/tor1kk/bms-buck-boost/blob/a1d7e0da24c8015752a5501ac164d43b3e7c72e0/BMS_Buck-Boost.kicad_pcb) · [GPL v3 文本，硬件适用范围待核](https://github.com/tor1kk/bms-buck-boost/blob/a1d7e0da24c8015752a5501ac164d43b3e7c72e0/LICENSE)

### GH04 单节锂电边充边用与升压 · MCP73871 + TPS61090

- 工况与证据｜PowerBoost 1000C Rev B 在一块板上组合负载分配充电器 U2 和升压级 U1，面向标称 3.7 V 锂电池及 5 V 设备，项目将输出目标写为 5.2 V。沿 `VBUS`、`VLIPO`、`VBAT`、`LBO` 可查供电与低电量提示路径。
- 迁移核对｜把外部输入限流、系统峰值功率和可用充电电流分列。测插拔瞬态、低电量大负载时的电池补流、充电器温升，以及轻载短线时负载端最大电压。输出、充电和内部开关的电流额定值分开核算。
- 原始资料｜[adafruit/Adafruit-PowerBoost-1000C](https://github.com/adafruit/Adafruit-PowerBoost-1000C/tree/683ff0cdcdb0c5389e83a829b78e04a77dc5cc65) · [原理图](https://github.com/adafruit/Adafruit-PowerBoost-1000C/blob/683ff0cdcdb0c5389e83a829b78e04a77dc5cc65/Adafruit%20PowerBoost%201000C%20Rev%20B.sch) · [PCB](https://github.com/adafruit/Adafruit-PowerBoost-1000C/blob/683ff0cdcdb0c5389e83a829b78e04a77dc5cc65/Adafruit%20PowerBoost%201000C%20Rev%20B.brd) · [CC BY-SA 3.0](https://github.com/adafruit/Adafruit-PowerBoost-1000C/blob/683ff0cdcdb0c5389e83a829b78e04a77dc5cc65/license.txt)

### GH05 双输入电源路径与防倒灌 · LM66200 理想二极管

- 工况与证据｜项目说明给出两路 2–5 V 输入，较高电压一路供电。板上引出 `VIN1`、`VIN2`、`VOUT`、`STATUS` 和低有效的 `!ON`，并用 1 MΩ 电阻下拉使能端。
- 迁移核对｜要求适配器优先时，先查两路电压容差是否重叠。若电池可能更高，单靠择高供电无法保证优先级。测慢斜坡交接和带载拔插，检查最小输出、反灌电流、状态抖动及受电端复位。保持电容初估可用 C ≥ I负载 × 断供时间 / 可用跌落，先扣除 ESR 瞬降。
- 原始资料｜[adafruit/Adafruit-LM66200-PCB](https://github.com/adafruit/Adafruit-LM66200-PCB/tree/a305a260e91be4643626c906667e9f58f7349832) · [原理图](https://github.com/adafruit/Adafruit-LM66200-PCB/blob/a305a260e91be4643626c906667e9f58f7349832/Adafruit%20LM66200%20Ideal%20Diode%20Breakout.sch) · [PCB](https://github.com/adafruit/Adafruit-LM66200-PCB/blob/a305a260e91be4643626c906667e9f58f7349832/Adafruit%20LM66200%20Ideal%20Diode%20Breakout.brd) · [CC BY-SA 3.0](https://github.com/adafruit/Adafruit-LM66200-PCB/blob/a305a260e91be4643626c906667e9f58f7349832/license.txt)

### GH06 USB-C PD 受电端 Sink 与负载开关 · STUSB4500

- 工况与证据｜SparkFun 受电板 U1 为 STUSB4500。原理图上从 `CC1`、`CC2` 查协商接口，从 `EN_SNK`、P 沟道 Q1、`VSNK` 查电源通路，从 `POWER_PDO2`、`POWER_PDO3`、SDA 和 SCL 查状态及配置。
- 迁移核对｜分别核对接入、协商完成、目标 PDO 不可用和拔出时下游允许的电压与电流。按实际合同和线缆能力限功率，实测开关导通浪涌及放电时序。下游要求固定输出时需另核稳压级。
- 原始资料｜[sparkfun/Power_Delivery_Board-USB-C](https://github.com/sparkfun/Power_Delivery_Board-USB-C/tree/42134985243912d4803d1ff985458e44d11f1ee0) · [原理图](https://github.com/sparkfun/Power_Delivery_Board-USB-C/blob/42134985243912d4803d1ff985458e44d11f1ee0/Hardware/SparkFun_STUSB4500_USB-PD.sch) · [PCB](https://github.com/sparkfun/Power_Delivery_Board-USB-C/blob/42134985243912d4803d1ff985458e44d11f1ee0/Hardware/SparkFun_STUSB4500_USB-PD.brd) · [硬件 CC BY-SA 4.0](https://github.com/sparkfun/Power_Delivery_Board-USB-C/blob/42134985243912d4803d1ff985458e44d11f1ee0/LICENSE.md)

### GH07 可调 USB PD 实验室电源 · STUSB4500 + LM5176

- 工况与证据｜作者设想最高 20 V 的 PD 受电，LM5176 四开关升降压输出 1.2–22 V，以 MCP4725 设定反馈、INA228 监测。README 明示尚未制板、装配或上电，也没有固件。ERC、DRC 结果仅覆盖设计文件。
- 迁移核对｜按每种 PD 合同核算 I输出 ≤ (P合同 − P输入侧辅助负载) × 效率 / V输出，再取与功率级、铜箔和连接器限值的较小者。先审查 DAC 复位码、转换器使能顺序和最高输出时 MOSFET 栅源电压。硬件过流保护与可编程恒流性能须分开验证。
- 原始资料｜[enkhbold470/pd-brick](https://github.com/enkhbold470/pd-brick/tree/dcbbc27f110f9bcaaa89b05e5cfb9eebb3ab864e) · [原理图](https://github.com/enkhbold470/pd-brick/blob/dcbbc27f110f9bcaaa89b05e5cfb9eebb3ab864e/kicad/pd_brick.kicad_sch) · [PCB](https://github.com/enkhbold470/pd-brick/blob/dcbbc27f110f9bcaaa89b05e5cfb9eebb3ab864e/kicad/pd_brick.kicad_pcb) · [CERN-OHL-S-2.0](https://github.com/enkhbold470/pd-brick/blob/dcbbc27f110f9bcaaa89b05e5cfb9eebb3ab864e/LICENSE)

### GH08 USB、直流与太阳能充电 · BQ24074 电源路径

- 工况与证据｜Adafruit 项目描述输入 5–10 V，在输入降到约 4.5 V 以下时减小取电。此处采用根目录原理图，USB-C、直流插座、BATT 和 SYSOUT 分列，能查到 `ISET`、`ILIM`、`ITERM` 及 `THERM` 网络。
- 迁移核对｜分别复核充电电流、输入限流和终止电流。把系统负载计入输入功率与线性充电器热耗。太阳能板要校核低温开路电压及弱光工作点。输入压降调节不能证明能跟踪任意光照下的最大功率点，另见 GH09、GH10。
- 原始资料｜[adafruit/Adafruit-BQ24074-PCB](https://github.com/adafruit/Adafruit-BQ24074-PCB/tree/844404b10e1a87820ee9cb9024d85f67f4bc4bfd) · [原理图](https://github.com/adafruit/Adafruit-BQ24074-PCB/blob/844404b10e1a87820ee9cb9024d85f67f4bc4bfd/Adafruit_BQ24074.sch) · [PCB](https://github.com/adafruit/Adafruit-BQ24074-PCB/blob/844404b10e1a87820ee9cb9024d85f67f4bc4bfd/Adafruit_BQ24074.brd) · [CC BY-SA 3.0](https://github.com/adafruit/Adafruit-BQ24074-PCB/blob/844404b10e1a87820ee9cb9024d85f67f4bc4bfd/license.txt)

### GH09 磷酸铁锂 LiFePO4 太阳能供电与 ESP32 低功耗 · CN3801

- 工况与证据｜作者报告用 6 V / 2 W 光伏板和 1500 mAh 磷酸铁锂电池，ESP32 深睡并每分钟唤醒连接 Wi-Fi。CN3801 用分压设定恒压式光伏工作点，原图另有 APX803L，PCB 可查 `/MPPT`、`/BAT+`、`/EN` 网络。
- 迁移核对｜电芯化学体系限定为 LiFePO4。按最差日照累计每日可收集能量，并计入夜间漏电、唤醒能量和连续阴天。复核电池最高电压与负载额定值，在低电量下验证无线发射电流脉冲和欠压恢复，避免反复重启。
- 原始资料｜[fadushin/solar-esp32](https://github.com/fadushin/solar-esp32/tree/c826552ff1640a4b03d96bf43c368183b3987a98) · [原理图](https://github.com/fadushin/solar-esp32/blob/c826552ff1640a4b03d96bf43c368183b3987a98/solar-esp32.sch) · [PCB](https://github.com/fadushin/solar-esp32/blob/c826552ff1640a4b03d96bf43c368183b3987a98/solar-esp32.kicad_pcb) · [BSD 三条款，见原文](https://github.com/fadushin/solar-esp32/blob/c826552ff1640a4b03d96bf43c368183b3987a98/LICENSE)

### GH10 12 V 或 24 V 电池组的光伏 MPPT 充电控制器 · Libre Solar 2420 HC

- 工况与证据｜作者标为已测试的 beta 原型。列出的光伏输入上限为 80 V，电池端为 10–32 V，充电电流上限 20 A，受电感电流限制。功率级有 LM5107、53 µH 电感及 INA186 电流检测，负载开关单独绘图。
- 迁移核对｜低温串联开路电压要计入容差及浪涌，热态最低功率点电压要留出给电池充电的压差。核对电感纹波峰值、反向阻断、电流采样、MOSFET 散热及负载端同时取电。不同端口的电压和电流上限不能直接相乘当作可用功率。
- 原始资料｜[LibreSolar/mppt-2420-hc](https://github.com/LibreSolar/mppt-2420-hc/tree/b1c11fee826d40b0465eae3dd58a15a336be2d7c) · [原理图](https://github.com/LibreSolar/mppt-2420-hc/blob/b1c11fee826d40b0465eae3dd58a15a336be2d7c/kicad/dcdc.sch) · [PCB](https://github.com/LibreSolar/mppt-2420-hc/blob/b1c11fee826d40b0465eae3dd58a15a336be2d7c/kicad/mppt-2420-hc.kicad_pcb) · [负载开关](https://github.com/LibreSolar/mppt-2420-hc/blob/b1c11fee826d40b0465eae3dd58a15a336be2d7c/kicad/load-switch.sch) · [CERN-OHL-W-2.0](https://github.com/LibreSolar/mppt-2420-hc/blob/b1c11fee826d40b0465eae3dd58a15a336be2d7c/LICENCE)

### GH11 3–16 串锂电 BMS 保护与分流器温升 · BQ76952

- 工况与证据｜Libre Solar BMS C1 支持按装配和配置选择串数。v0.3 报告用双向电源模拟电池，在 13 V、69 A 充电、安装散热器、环境约 18 °C 下运行 60 分钟，分流器达到 45.6 °C。报告中的 100 A 温升约 58 K 来自 27.6 × (100/69)² 外推。
- 迁移核对｜100 A 不能列为该次温升实测。按实际铜厚、分流器、MOSFET、散热器和环境复核热稳态，核对串数配置、采样线开路、温度保护及故障恢复。报告注明固件测试期间有修改，引用时记录硬件和固件版本。
- 原始资料｜[LibreSolar/bms-c1](https://github.com/LibreSolar/bms-c1/tree/7c2dcc1c4f266ce2a977c386ddaa4319f1ed1095) · [原理图](https://github.com/LibreSolar/bms-c1/blob/7c2dcc1c4f266ce2a977c386ddaa4319f1ed1095/kicad/bq76952.kicad_sch) · [PCB](https://github.com/LibreSolar/bms-c1/blob/7c2dcc1c4f266ce2a977c386ddaa4319f1ed1095/kicad/bms-c1.kicad_pcb) · [功率开关](https://github.com/LibreSolar/bms-c1/blob/7c2dcc1c4f266ce2a977c386ddaa4319f1ed1095/kicad/power-part.kicad_sch) · [v0.3 测试报告](https://github.com/LibreSolar/bms-c1/blob/7c2dcc1c4f266ce2a977c386ddaa4319f1ed1095/testing/v0.3/README.md) · [CERN-OHL-W-2.0](https://github.com/LibreSolar/bms-c1/blob/7c2dcc1c4f266ce2a977c386ddaa4319f1ed1095/LICENCE)

### GH12 ESP32 隔离 PoE 受电与版本冲突 · TPS2375

- 工况与证据｜OLIMEX 项目首页提及 Si3402-B，但所选 **Rev.J** 的原理图和 PCB 都列出 TPS2375PW、TX4138 和 F0505S-2WR2。处理该板时优先匹配板号和同版 BOM，避免把其他修订的芯片特性带入计算。
- 迁移核对｜从以太网受电、前级降压、隔离模块到负载逐级做功率预算，复核启动浪涌与低负载维持供电。检查 USB、编程器、屏蔽和外部接地是否跨越隔离边界。耐压、连续工作电压和成品安规须分别查证。
- 原始资料｜[OLIMEX/ESP32-POE-ISO](https://github.com/OLIMEX/ESP32-POE-ISO/tree/c19307ecd8a9d8c5703de7a1571cd89945e39c01) · [原理图](https://github.com/OLIMEX/ESP32-POE-ISO/blob/c19307ecd8a9d8c5703de7a1571cd89945e39c01/HARDWARE/ESP32-PoE-ISO-Rev.J/ESP32-PoE-ISO_Rev_J.sch) · [PCB](https://github.com/OLIMEX/ESP32-POE-ISO/blob/c19307ecd8a9d8c5703de7a1571cd89945e39c01/HARDWARE/ESP32-PoE-ISO-Rev.J/ESP32-PoE-ISO_Rev_J.kicad_pcb) · [硬件 CERN OHL 1.2，按 README 声明](https://github.com/OLIMEX/ESP32-POE-ISO/blob/c19307ecd8a9d8c5703de7a1571cd89945e39c01/README.md)

### GH13 24 V 转 12 V 双相交错同步 Buck · STM32G474

- 工况与证据｜作者的设计目标为两相各 200 kHz、相差 180°、总电流 20 A。v1.0 实测表中，24 V 输入时的负载调整率覆盖 0–10 A，峰值效率 97.4% 对应 16 V 输入、12 V / 8 A 输出。本提交列有 v1.1 制造资料，功率页有 UCC27282 和两组开关节点。
- 迁移核对｜按每相 200 kHz 及最差均流误差校核单相电感峰值，合成纹波按占空比和相位计算。同步检查采样时刻、数字延迟、死区及单相过流。峰值效率不可用于 24 V 输入、12 V / 20 A 输出工况的热设计，须另取该点损耗。
- 原始资料｜[Natchpai/LQRx-InterleavedBuck](https://github.com/Natchpai/LQRx-InterleavedBuck/tree/56691cb97af76e9898dbdcd7eec4efdc7e95aa67) · [原理图](https://github.com/Natchpai/LQRx-InterleavedBuck/blob/56691cb97af76e9898dbdcd7eec4efdc7e95aa67/2Phase_SynchBuck.kicad_sch) · [PCB](https://github.com/Natchpai/LQRx-InterleavedBuck/blob/56691cb97af76e9898dbdcd7eec4efdc7e95aa67/2Phase_SynchBuck.kicad_pcb) · [功率级](https://github.com/Natchpai/LQRx-InterleavedBuck/blob/56691cb97af76e9898dbdcd7eec4efdc7e95aa67/power_state.kicad_sch) · [模拟前端](https://github.com/Natchpai/LQRx-InterleavedBuck/blob/56691cb97af76e9898dbdcd7eec4efdc7e95aa67/analog_frontEnd.kicad_sch) · [CERN-OHL-S-2.0](https://github.com/Natchpai/LQRx-InterleavedBuck/blob/56691cb97af76e9898dbdcd7eec4efdc7e95aa67/LICENSE)

### GH14 双通道可编程实验室电源 CC/CV 与远端采样 · EEZ H24005

- 工况与证据｜项目默认恒压范围 0–40 V，恒流量程 0–500 mA 和 0–5 A。r5B13a 的 KiCad 工程分为 LTC3864 预稳压、含 IRFP250N 的后级、CC/CV 与远端采样保护等页面。板上可追踪 `SENSE1+`、`SENSE1-` 与相应输出端。
- 迁移核对｜先核实允许的电压、电流、功率组合。比较低压大电流和高压小电流时后级的压差、功耗与线性安全工作区。验证恒流恒压切换、长线容性负载稳定性及远端采样开路保护。涉及市电的部分应由具备资质的人员按适用安规独立评审。
- 原始资料｜[eez-open/psu-hw](https://github.com/eez-open/psu-hw/tree/eef089135b58d398419a0d1138970fe71320d6a7) · [原理图](https://github.com/eez-open/psu-hw/blob/eef089135b58d398419a0d1138970fe71320d6a7/Consolidated/KiCad/EEZ%20PSU%20consolidated%20r5B13a.sch) · [PCB](https://github.com/eez-open/psu-hw/blob/eef089135b58d398419a0d1138970fe71320d6a7/Consolidated/KiCad/EEZ%20PSU%20consolidated%20r5B13a.kicad_pcb) · [预稳压](https://github.com/eez-open/psu-hw/blob/eef089135b58d398419a0d1138970fe71320d6a7/Consolidated/KiCad/Power_pre-regulator.sch) · [后级](https://github.com/eez-open/psu-hw/blob/eef089135b58d398419a0d1138970fe71320d6a7/Consolidated/KiCad/Post-regulator.sch) · [TAPR OHL 1.0](https://github.com/eez-open/psu-hw/blob/eef089135b58d398419a0d1138970fe71320d6a7/LICENSE.TXT)

### GH15 CH224K + INA219 USB-C PD 诱骗与功耗监测

- 工况与证据｜Rev 1.0 原理图列 U2 CH224K、ATtiny814、INA219AIDR 和 78L33。hardware 目录含原理图、BOM 和 Gerber。仓库 README 另指向 EasyEDA 工程。
- 迁移核对｜先按 5 V 回退、目标档合同成立、线缆拔插三种状态核对负载使能。高压档复核稳压器热损耗、分流器压降和 ADC 共模范围。硬件与固件的许可范围分别确认。
- 原始资料｜[wagiminator/ATtiny814-USB-PD-Adapter](https://github.com/wagiminator/ATtiny814-USB-PD-Adapter/tree/9414abc7c061bef7bcfab30f8c072da66f77ee95) · [原理图](https://github.com/wagiminator/ATtiny814-USB-PD-Adapter/blob/9414abc7c061bef7bcfab30f8c072da66f77ee95/hardware/USB_PD_Adapter_schematic.pdf) · [制造文件](https://github.com/wagiminator/ATtiny814-USB-PD-Adapter/tree/9414abc7c061bef7bcfab30f8c072da66f77ee95/hardware) · [许可](https://github.com/wagiminator/ATtiny814-USB-PD-Adapter/blob/9414abc7c061bef7bcfab30f8c072da66f77ee95/LICENSE)

### GH16 CH224K 硬件拨码选压 · USB-C PD 取电

- 工况与证据｜LaskaKit HW 的 v1.1 原理图列出拨码开关 DSHP03TS-S、CFG1–3 和 PG，适合与 GH15 的 MCU 方案对比。
- 迁移核对｜检查开关过渡态、上电默认档和未协商时的下游欠压保护。高压能力取决于源、线、受电端的共同支持，不能凭接口或拨码判定。许可适用范围待核。
- 原始资料｜[LaskaKit/USB-C-PD-CH224K-Decoy](https://github.com/LaskaKit/USB-C-PD-CH224K-Decoy/tree/883b493d7e5046b8e097fa703f39ec294ddc420a) · [原理图](https://github.com/LaskaKit/USB-C-PD-CH224K-Decoy/blob/883b493d7e5046b8e097fa703f39ec294ddc420a/HW/USB-C-PD-CH224K_v1_1.pdf) · [许可](https://github.com/LaskaKit/USB-C-PD-CH224K-Decoy/blob/883b493d7e5046b8e097fa703f39ec294ddc420a/LICENSE.txt)

### GH17 BatteryBoost · 3.7 V 锂电升至 5–24 V，KiCad

- 工况与证据｜作者仍计划补测。原理图列 AP34063S8G-13、TP4056、AP9101CK6、150 µH 电感和 0.3 Ω 电阻。仓库提供独立 PCB。
- 迁移核对｜先核限流和电感峰值，再用最低电芯电压反算 24 V 可带负载。复核开关管应力、可调分压开路、充电终止和负载共享。不能将目标电压当成满载实测。
- 原始资料｜[stasiselectronics/BatteryBoost](https://github.com/stasiselectronics/BatteryBoost/tree/abb756bcf4a47de2f1f3ff5da9050adb73920a2b) · [原理图](https://github.com/stasiselectronics/BatteryBoost/blob/abb756bcf4a47de2f1f3ff5da9050adb73920a2b/BatteryBoost.sch) · [PCB](https://github.com/stasiselectronics/BatteryBoost/blob/abb756bcf4a47de2f1f3ff5da9050adb73920a2b/BatteryBoost.kicad_pcb) · [CERN-OHL-S-2.0](https://github.com/stasiselectronics/BatteryBoost/blob/abb756bcf4a47de2f1f3ff5da9050adb73920a2b/LICENCE.txt)

### GH18 TP4056 + DW01A + FS8205A + MT3608 · 单节锂电 5 V / 12 V 升压

- 工况与证据｜项目说明标出 USB-C、线性充电、保护和两档输出。KiCad 原理图含两只 5.1 kΩ、SS34、22 µH 和切换开关。根目录未见独立许可文件，复用授权待核。
- 迁移核对｜核对 CC1/CC2 独立下拉、保护 MOS 方向及 BAT/OUT 回路。边充边带载时确认终止电流和热调节，需电源路径管理时对照 BD13。检查换档时 FB 悬空和低电量输入电流。
- 原始资料｜[devKOff/pcb-lipo-power-management-system](https://github.com/devKOff/pcb-lipo-power-management-system/tree/3f1e3dd02de5f3b7b7cc4961a35ca0819425e333) · [原理图](https://github.com/devKOff/pcb-lipo-power-management-system/blob/3f1e3dd02de5f3b7b7cc4961a35ca0819425e333/project2.kicad_sch) · [PCB](https://github.com/devKOff/pcb-lipo-power-management-system/blob/3f1e3dd02de5f3b7b7cc4961a35ca0819425e333/project2.kicad_pcb)

### GH19 RP605K333B · 低静态电流 3.3 V 升降压与电池采样

- 工况与证据｜README 列出 1.8–5.5 V 输入、3.3 V 输出、最高 300 mA 与 VIN/3 监测端。v1 目录有原理图、板图和 BOM。
- 迁移核对｜按实际输入重新查可用电流。测睡眠电流时单独列出采样使能、ADC 泄漏、上下拉和反灌，芯片工作静态电流不能代表整板待机。
- 原始资料｜[azerimaker/olmBoard-RP605x](https://github.com/azerimaker/olmBoard-RP605x/tree/37245dccdadf663711074f00798fed6fd6512b02) · [原理图](https://github.com/azerimaker/olmBoard-RP605x/blob/37245dccdadf663711074f00798fed6fd6512b02/hardware/olmBoard-RP605x-v1/olmBoard-RP605x-v1.kicad_sch) · [PCB](https://github.com/azerimaker/olmBoard-RP605x/blob/37245dccdadf663711074f00798fed6fd6512b02/hardware/olmBoard-RP605x-v1/olmBoard-RP605x-v1.kicad_pcb) · [CERN-OHL-S-2.0](https://github.com/azerimaker/olmBoard-RP605x/blob/37245dccdadf663711074f00798fed6fd6512b02/LICENSE)

### GH20 Libre Solar 1210 HUS · 12 V 光伏 MPPT 充电与双 USB

- 工况与证据｜仓库标为评估阶段，光伏输入上限 40 V、充电及负载各标最大 10 A。手册说明电池反接保护会熔断保险丝。KiCad 中有独立 DCDC、辅助电源和 MCU 图纸。
- 迁移核对｜对照 GH10，检查面板低温开路电压、采样与反向阻断路径、USB 并发功率及熔断后的维修方式。不能把保护动作等同无损恢复。
- 原始资料｜[LibreSolar/mppt-1210-hus](https://github.com/LibreSolar/mppt-1210-hus/tree/a0c386ace7cef04c25985b522b478e124d3d936f) · [主功率级](https://github.com/LibreSolar/mppt-1210-hus/blob/a0c386ace7cef04c25985b522b478e124d3d936f/kicad/dcdc.sch) · [辅助电源](https://github.com/LibreSolar/mppt-1210-hus/blob/a0c386ace7cef04c25985b522b478e124d3d936f/kicad/power_supply.sch) · [PCB](https://github.com/LibreSolar/mppt-1210-hus/blob/a0c386ace7cef04c25985b522b478e124d3d936f/kicad/mppt-1210-hus.kicad_pcb) · [CERN-OHL-W-2.0](https://github.com/LibreSolar/mppt-1210-hus/blob/a0c386ace7cef04c25985b522b478e124d3d936f/LICENCE)

### GH21 Microchip EPC9143 · 两相同步 Buck 数字控制固件

- 工况与证据｜300 W、12 V 输出的参考设计，README 指向 Rev 4.0 和 dsPIC33CK。固件按 config、fault_handler 与 power_control 划分。Microchip 许可限制在其产品使用。
- 迁移核对｜核对硬件版本、ADC 比例和采样时刻、PWM 死区、相间均流与故障锁存。不能把连续域补偿参数直接写入离散控制器。
- 原始资料｜[microchip-pic-avr-solutions/epc9143-power-advanced-voltage-mode-control](https://github.com/microchip-pic-avr-solutions/epc9143-power-advanced-voltage-mode-control/tree/bad4d0471bd043875c2e4fb0f8898151be02cef4) · [源码目录](https://github.com/microchip-pic-avr-solutions/epc9143-power-advanced-voltage-mode-control/tree/bad4d0471bd043875c2e4fb0f8898151be02cef4/epc9143-avmc.X/sources) · [Microchip 条款](https://github.com/microchip-pic-avr-solutions/epc9143-power-advanced-voltage-mode-control/blob/bad4d0471bd043875c2e4fb0f8898151be02cef4/LICENSE.txt)

### GH22 LTspicePowerSim · Type II 补偿与 FRA 仿真

- 工况与证据｜Gallery 列出 Type II/III、Boost 电压与峰值电流模式等例子。TYPE2_FRA 目录含可编辑 .asc 和绘图配置。本次核对目录，未运行仿真。
- 迁移核对｜先复核误差放大器是运放还是 OTA，再对齐控制方式、注入点、环路方向和单位。补偿网络自身的频响不能代替整个变换器的开环增益。
- 原始资料｜[kosokno/LTspicePowerSim](https://github.com/kosokno/LTspicePowerSim/tree/6ea72ff91c596e4191be064d803d6798b45cd56b) · [例库](https://github.com/kosokno/LTspicePowerSim/blob/6ea72ff91c596e4191be064d803d6798b45cd56b/Gallery.md) · [Type II 原理图](https://github.com/kosokno/LTspicePowerSim/blob/6ea72ff91c596e4191be064d803d6798b45cd56b/example/01_ControlAndCompensation/01_AnalogCompensation/TYPE2_FRA/TYPE2_FRA.asc) · [MIT](https://github.com/kosokno/LTspicePowerSim/blob/6ea72ff91c596e4191be064d803d6798b45cd56b/LICENSE)
