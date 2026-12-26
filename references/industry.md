# 厂商电源设计案例与迁移检查

核对日期为 2026-12-25。“依据”区分规格和厂商样板实测，“迁移”提供工程复核建议。比较前对齐测试工况、测点、硬件版本和判据。引用时保留案例编号、手册版本与表图号。

- 板级电源树、PLC 输入保护、热插拔看 IN01–IN03，PoE 受电端看 IN04–IN05，车载瞬态与隔离偏置看 IN06–IN07。
- 小功率模块、离线反激、电机峰值、LED 看 IN08–IN12，USB-C 单口、双口、EPR 看 IN13–IN15。
- PFC、LLC、移相全桥、工业充电看 IN16–IN20。高压案例仅用于方案比较和专业评审。绝缘等级、工作电压、爬电和电气间隙、海拔、接地、泄放及测量隔离均按目标产品和适用标准复核。耐压测试值不能当连续工作电压，参考板测试也不能代替整机认证。

### IN01 TI TIDA-01480 · 5 V 输入的 Zynq UltraScale+ 与 DDR 多轨供电

- **依据**　ZU2CG–ZU5EV 方案用 5 V / 6 A 电源，提供 17 路可配置电源轨。表 1 中 VCCINT 相关轨列出 0.85 或 0.9 V、±3%、≤9.1 A。表 2 是默认装配、空载、手持万用表的直流读数。
- **迁移**　按实际 FPGA 型号、速度等级、收发器和 DDR 配置重建共轨关系。先在电源树检查同时峰值与时序，再把 0.85 V × 3% = 25.5 mV 单侧总容差分配给设定误差、压降、纹波和瞬态。空载读数无法验证芯片焊球处的动态余量。
- **原文**　[TI TIDUDN1B，第 1 页、表 1–2](https://www.ti.com/lit/pdf/TIDUDN1) · [设计文件](https://www.ti.com/tool/TIDA-01480)

### IN02 TI TIDA-00233 · PLC 24 V / 10 A 电子保险丝与反接保护

- **依据**　LM5069-2 配合 LM5050-1 和外部 MOSFET。表 2 中测得 OCP 10.3 A、过压断开 32.5 V、恢复 30.5 V，板级静态电流 7.6 mA。封面列出的 0.5 mA 与表中数据不同，表 1 注脚单列两只指示灯在 24 V 下合计 4.4 mA。
- **迁移**　先确定待机预算包含哪些支路，再按电流采样误差、线束压降、短路能量和 MOSFET 安全工作区复核。表中标为 TBM 的保护延时仍待实测，不能直接使用规格列作为实测结果。
- **原文**　[TI TIDU415，表 1–2、图 16–17](https://www.ti.com/lit/pdf/TIDU415) · [原理图及 BOM 入口](https://www.ti.com/tool/TIDA-00233)

### IN03 ST STEVAL-EFUSE01 · 8–48 V 热插拔与受控上电

- **依据**　STEF01 评估板标注峰值 6 A，支持可调欠压锁定、输出钳位、过载阈值与输出斜率。外加 MOSFET 可实现反向电流阻断，热保护支持锁存或重试。
- **迁移**　先查外部阻断管是否装配。用 I ≈ C × ΔV / Δt 估算电容充电分量，例如 2 200 µF 在 20 ms 升至 24 V 已需约 2.64 A，另加启动负载。校核最慢斜率下的线性区耗散和反复重试温升，6 A 峰值不可直接当连续电流。
- **原文**　[ST DB3920 Rev 1，第 1–2 页](https://www.st.com/resource/en/data_brief/steval-efuse01.pdf)

### IN04 ST STEVAL-POE001V1 · 四对线 PoE 受电端前级

- **依据**　PM8805 集成两组有源整流桥、热插拔 MOSFET 及 IEEE 802.3bt 单签名 PD 接口。T0、T1、T2 指示分类结果，PGD 用于使能下游 DC/DC。表 1 的 VOUT 测点位于热插拔管后。
- **迁移**　把 PSE 供电、线损、PD 分类获准功率、整流与后级转换分开核算。记录最差线阻下的启动电压、浪涌、PGD 和轻载维持供电信号 MPS。该前级没有承诺稳压后的负载功率。
- **原文**　[ST DB3668 Rev 4，第 1 页、表 1](https://www.st.com/resource/en/data_brief/steval-poe001v1.pdf)

### IN05 TI PMP20878 · 40–57 V 转 24 V / 3 A 隔离 PoE 正激

- **依据**　TI 将 TPS2373 受电接口与 UCC2897A 有源钳位正激、同步整流配合。测试报告第 1 页在 48 V、3 A 下给出 PoE 端效率 92.3%、转换级效率 93.1%，PoE 输入电流 1.632 A。
- **迁移**　该测点输入功率约 78.34 W。先查实际协商与布线能否为 PD 提供这一功率，再定连续输出上限。报告来自 2017 年，项目页注明 802.3bt-ready，不能据此声称已满足目标标准的全链路功率与互操作要求。
- **原文**　[TI TIDUDB0，Rev A 第 1 页](https://www.ti.com/lit/pdf/TIDUDB0) · [PMP20878 工况和设计文件](https://www.ti.com/tool/PMP20878)

### IN06 TI TIDA-01167 · 12 V / 24 V 车载电池输入与抛负载保护

- **依据**　LM5060-Q1 方案的 24 V 系统测试中，源阻抗 4 Ω、持续参数 td = 200 ms。图 45 在 150 V 脉冲时记录输出 26.8–75 V，图 46 在 175 V 脉冲时记录 6.8–81 V。
- **迁移**　把残余过压和瞬间欠压同时带入下游选型。例如 60 V 绝对最大额定值的后级无法直接承受这两组峰值。按 OEM 规定的波形、温度、脉冲次数和功能等级重新核算 TVS、MOSFET 与掉电保持。
- **原文**　[TI TIDUC41A，表 1、图 44–47](https://www.ti.com/lit/pdf/TIDUC41) · [设计文件](https://www.ti.com/tool/TIDA-01167)

### IN07 TI PMP22817 · 车载 SEPIC 预稳压与 SiC 隔离栅极偏置

- **依据**　LM5156 预稳压级的连续输入为 9–18 V，6 V 跌落和 42 V 浪涌属于异常工况。表 1-4 标明 24 V / 130 mA，后级目标为 +15 V / −5 V。报告明确测试重点在 SEPIC，长时间极端输入测试需风冷。
- **迁移**　分别记录稳态、跌落和浪涌的持续时间。按总栅电荷、栅压摆幅和开关频率估算每个开关的平均驱动功耗，再加入静态损耗和隔离级效率。驱动峰值电流与偏置电源连续供电能力须分列。
- **原文**　[TI TIDT256A，表 1-4、§1.6、图 2-1 至 2-4](https://www.ti.com/lit/pdf/TIDT256) · [隔离器件版本说明](https://www.ti.com/tool/PMP22817)

### IN08 RECOM RAC05-05SK · 工控与物联网 5 W 封装 AC/DC 模块选型

- **依据**　系列手册列出 85–264 VAC 输入、5 V / 1 A 输出、最大容性负载 6 000 µF。80% 为 25 °C、230 VAC、满载恒阻的典型效率。0.1 m/s 自然对流下，满载环境范围为 −25 至 +50 °C。
- **迁移**　封闭机壳同时查环境温度与输入降额曲线，不能把 +70 °C 当满载上限。若比较纹波，按注 3 复现实测端 0.1 µF MLCC 与 10 µF 电解并联条件，记录 20 MHz 带宽。另核对上游熔断和浪涌配合。
- **原文**　[RECOM RAC05-K，2023-10 版，PA-1 选型表与注 1–3、温度及输入降额曲线](https://recom-power.com/pdf/Powerline_AC-DC/RAC05-K.pdf)

### IN09 Power Integrations RDR-1090 · 家电 12 V / 1 A 隔离反激

- **依据**　TNY5071K 方案覆盖 85–265 VAC，第 7 页列出 12 V ±5% 及 20 MHz 带宽下 240 mV 纹波指标。每个输入点预热 15 分钟后，厂商测得 85 VAC 满载效率 84.6%，230 VAC 为 87.0%。
- **迁移**　按低压端满载核算整流、绕组与开关损耗。若后级是模拟负载，先核对允许带宽和噪声，再决定是否需要后级滤波或 LDO，并计入压差与温升。
- **原文**　[PI RDR-1090 Rev A，第 7、24 页](https://www.power.com/sites/default/files/documents/rdr-1090_12w_isolated_flyback_appliances_tinyswitch-5_20260427.pdf)

### IN10 Power Integrations DER-1025 · 90–480 VAC 工业宽输入隔离反激

- **依据**　INN3629C 方案输出 12 V / 5 A。表 10 的 90 VAC 满载效率为 89.6%，四点平均为 91.4%。表 12、14 的 230 VAC 与 480 VAC 满载效率分别为 93.2% 和 92.4%。
- **迁移**　热预算取对应输入与负载点。90 VAC 满载行的 66.6 W 输入减 59.7 W 输出约为 6.9 W 损耗。480 VAC 端还要重查整流峰值、变压器反射电压、漏感尖峰及浪涌，开关额定耐压本身无法说明裕量。
- **原文**　[PI DER-1025 Rev A，第 6 页及表 10、12、14](https://www.power.com/sites/default/files/documents/DER-1025_60W_12V5A_90-480VAC_Iso_Fly_Industrial_INN3629C_20260531.pdf)

### IN11 Power Integrations DER-1113 · 电机启动用 80 W 连续 / 420 W 峰值反激

- **依据**　TOP7078E 方案为 180–265 VAC 输入，28 V 输出。规格表规定 15 A 峰值持续 5 s。图 47–48 用 2.89 A → 15 A（5 s）→ 2.89 A 验证原边动态应力。表 1 中常态电流写作 2.8 A，与波形工况有差异。
- **迁移**　将峰值持续时间、重复周期、堵转保护和恢复时间写进负载谱。单次峰值相对 80 W 连续值多输出约 1.7 kJ，需核对供电来源、过载定时、变压器饱和、整流器应力和重复启动温升。
- **原文**　[PI DER-1113 Rev A，表 1、图 47–48、61–62](https://www.power.com/sites/default/files/documents/der-1113_80w_flyback_garage_door_opener_420w_peak_topswitchgan.pdf)

### IN12 TI TIDA-01464 · 200 W 调光 LED，CCM PFC 与双开关反激

- **依据**　85–305 VAC 输入，项目页给出 100–200 V 可调输出和 0–10 V 调光。表 7 在 230 VAC / 50 Hz、10 V 调光下测得 196 V / 1 A、效率 91.93%、PF 0.99。调光降到 5 V 时为 186.9 V / 0.496 A、效率 90.71%、PF 0.972。
- **迁移**　针对 LED 串冷热压降，分别校核恒流调节范围、低亮度闪烁、开路限压和异常支路。谐波、功率因数和效率应按多个调光点呈现。
- **原文**　[TI TIDUD96，表 1、6–11](https://www.ti.com/lit/pdf/TIDUD96) · [TIDA-01464 输出和设计文件](https://www.ti.com/tool/TIDA-01464)

### IN13 ST EVLONE65W · 65 W USB-C PD 单口 PPS 有源钳位反激

- **依据**　ST-ONE 配合 MasterGaN4，90–265 VAC 输入。手册列出 5 组固定 PDO、2 组 PPS APDO，20 V 固定档为 3.25 A，整板最大 65 W。PPS 的电压、电流设定步长分别为 20 mV、50 mA。
- **迁移**　将板级总功率、每档限流、协议协商与线缆额定值同时作为约束。例如 21 V × 3.25 A 超过 65 W，不能把 APDO 的两个上限直接相乘当保证值。原理图和 BOM 用于核对钳位回路、隔离和同步整流。
- **原文**　[ST DB4736 Rev 2，第 1 页、图 1 和 BOM](https://www.st.com/resource/en/data_brief/evlone65w.pdf)

### IN14 Power Integrations DER-1065 · 90 W 双口 USB-C 共享功率

- **依据**　100–132 VAC 输入，每口有独立反激，单口启用均流时可达 20 V / 4.5 A。两口同时工作时每口 20 V / 2.25 A，总计 90 W。第 10 页还列出各电压档不同的电流上限。
- **迁移**　建立单口、双口及热插拔重新协商三类场景。注意两口各 15 V / 2.5 A 时总计 75 W。记录插拔期间的掉压、端口回灌及温升，原输入范围不含 220 VAC。
- **原文**　[PI DER-1065 Rev A，第 1 页、§2.1](https://www.power.com/sites/default/files/documents/der-1065_90w_usb_pd_3_dual_port_wall_outlet_using_innoswitch5-pro.pdf)

### IN15 Power Integrations DER-1077 · 140 W USB PD 3.2 EPR 与 PFC

- **依据**　90–265 VAC 输入，INN5377F-H905、PFS5277F 和 PDC2 配合，固定 PDO 最高 28 V / 5 A。§11.3 的效率在室温满载预热 30 分钟后于反激输出电容处测量，28 V 档满载在 115 VAC、230 VAC 分别为 94.7%、95.6%。
- **迁移**　负载端效率另扣端口开关、连接器及线缆损耗。按 EPR 合同、线缆识别、退出 EPR 后的放电时序与输出保护逐档验证，分清固定 PDO、SPR PPS 和 EPR AVS。
- **原文**　[PI DER-1077 Rev A，第 1、43、48 页](https://www.power.com/sites/default/files/documents/der-1077_140w_usb_pd_3pt2_power_strip_innoswitch5-pro_hiperpfs-5.pdf)

### IN16 NXP TEA2016DB1519v2 · 12 V / 20 A 数字可配置 PFC + LLC

- **依据**　产品页 Kit Contains 列出 240 W、12 V / 20 A 的 v2 样板。TEA2016AAT 将 PFC 与 LLC 控制集成于 SO16，保护可配置为锁存、重启或有限次重试后锁存。页面提供 UM11234 Rev 2 手册入口，需账户，本条仅采用公开页面。
- **迁移**　归档硬件版本、控制参数和保护重试策略。输入范围、热条件及实测效率待核对板级报告。芯片组合的空载功耗宣传值不能直接作为整机上限。
- **原文**　[NXP TEA2016DB1519，Overview、Features、Kit Contains、User Guide](https://www.nxp.com/design/design-center/development-boards-and-designs/TEA2016DB1519)

### IN17 TI TIDA-010062 · 1 kW 服务器 GaN 图腾柱 PFC + 半桥 LLC

- **依据**　12 V 输出，表 1-1 分别列出低线 100–132 VAC、高线 180–264 VAC。表 3-5 在 230 VAC、PFC 输出约 105.48 W 时，不含控制与驱动损耗的效率为 97.65%，计入后为 95.80%。表 3-6、3-7 分别列出 LLC 和系统结果。
- **迁移**　保持各级测试功率点和辅助供电口径一致。表 3-7 最后一列只计驱动，仍需另核对控制功耗。评估过零失真、死区、共模电流、输出铜损、保持时间和负载阶跃，不将两个不同负载点的峰值效率相乘。
- **原文**　[TI TIDUET7G，表 1-1、3-5 至 3-7、图 3-54 至 3-57](https://www.ti.com/lit/pdf/TIDUET7) · [电路与控制资料](https://www.ti.com/tool/TIDA-010062)

### IN18 Power Integrations DER-1060 · 400 V 母线至 60 V / 27.5 A 的 1.65 kW LLC

- **依据**　HiperLCS-2 半桥同步整流，规格列出 380–420 VDC。厂商网页称半载效率高于 98%，Rev A 报告第 41 页的 400 VDC 半载为 97.5%，满载为 96.8%。第 38 页曲线给出的输入点为 380、390 和 400 VDC。
- **迁移**　按实测表并列出网页差异。用 1 650 W 与 96.8% 估算此 DC/DC 级损耗约 54.5 W，前级 PFC 另计。补验 420 V 端的增益范围、软开关、同步整流时序及温升。
- **原文**　[PI DER-1060 Rev A，第 8、38–41 页](https://www.power.com/sites/default/files/documents/der-1060_1650w_dc-dc_llc_resonant_half-bridge_sr_hiperlcs-2_20250303.pdf) · [厂商网页摘要](https://www.power.com/design-support/design-examples/der-1060-1650-w-dc-dc-llc-resonant-half-bridge-converter-sr-using-hiperlcs-2-chipset)

### IN19 ST STEVAL-ISA172V2 · 2 kW 数字交错 PFC 与移相全桥

- **依据**　90–264 VAC 输入，输出可选 48 V 或 52 V，标称 2 kW、最大 42 A。前级两相交错 PFC 为 60 kHz，后级移相全桥 ZVS 与同步整流为 100 kHz。两颗 STM32F334 分级控制，采用强迫风冷。
- **迁移**　若以 2 kW 为连续功率预算，52 V 档约为 38.46 A，仍需核实低线、环境与风量限制。检查两相均流、轻载失去 ZVS、辅助电源启动、通信中断和风扇失效。
- **原文**　[ST DocID029425 Rev 2，第 1–2 页及第 3 页起的分级原理图](https://www.st.com/resource/en/data_brief/steval-isa172v2.pdf)

### IN20 TI PMP8740 · 工业 2 kW 可调 AC/DC 电源与电池充电

- **依据**　升压 PFC 配合移相全桥。报告第 1 页列 90–264 VAC 输入、0–32 V 输出、最大 62.5 A。输入限流 10 A RMS，200 VAC 以下会限功率。第 3 页效率测试使用 230 VAC / 50 Hz。
- **迁移**　输出上界取额定功率、输出限流和输入能力三者最小值。示例假设 115 VAC、PF 0.99、效率 92%，则 115 × 10 × 0.99 × 0.92 ≈ 1 047 W，未计其他降额。充电应用另查电池化学体系、BMS、恒压转接和反向电流。
- **原文**　[TI TIDT140，第 1–4 页](https://www.ti.com/lit/pdf/TIDT140) · [PMP8740 设计文件](https://www.ti.com/tool/PMP8740)
