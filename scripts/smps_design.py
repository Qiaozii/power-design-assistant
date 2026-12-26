#!/usr/bin/env python3
"""开关电源（Buck / Boost / 反相 Buck-Boost）与 LDO 元件计算与设计检查。

示例:
    python smps_design.py --topology buck --vin 12 --vout 5 --iout 2 --fsw 500 \
        --ripple-ratio 0.3 --ripple-mv 50 --esr-mohm 10 --isat 8 --step-a 1 --fc-khz 50 --vref 0.8
    python smps_design.py --topology boost --vin 3.7 --vout 12 --iout 1 --fsw 500
    python smps_design.py --topology ibb --vin 5 --vout 5 --iout 1 --fsw 500
    python smps_design.py --topology ldo --vin 5 --vout 3.3 --iout 0.5 --rth-ja 60 --ta 40
    python smps_design.py --design design.json

仅依赖 Python 3 标准库。退出码: 0 = 无 FAIL；1 = FAIL 或数据校验错误；2 = 命令用法错误或异常。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

E96 = [
    100, 102, 105, 107, 110, 113, 115, 118, 121, 124, 127, 130, 133, 137, 140, 143, 147, 150,
    154, 158, 162, 165, 169, 174, 178, 182, 187, 191, 196, 200, 205, 210, 215, 221, 226, 232,
    237, 243, 249, 255, 261, 267, 274, 280, 287, 294, 301, 309, 316, 324, 332, 340, 348, 357,
    365, 374, 383, 392, 402, 412, 422, 432, 442, 453, 464, 475, 487, 499, 511, 523, 536, 549,
    562, 576, 590, 604, 619, 634, 649, 665, 681, 698, 715, 732, 750, 768, 787, 806, 825, 845,
    866, 887, 909, 931, 953, 976,
]
E24 = [100, 110, 120, 130, 150, 160, 180, 200, 220, 240, 270, 300, 330, 360, 390, 430, 470, 510, 560, 620, 680, 750, 820, 910]


def dwidth(s: str) -> int:
    import unicodedata

    w = 0
    for ch in str(s):
        w += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return w


def pad(s: Any, width: int) -> str:
    s = str(s)
    return s + " " * max(0, width - dwidth(s))


def table(headers: list[str], rows: list[list[Any]]) -> str:
    cols = len(headers)
    widths = [dwidth(h) for h in headers]
    for r in rows:
        for i in range(cols):
            widths[i] = max(widths[i], dwidth(r[i]) if i < len(r) else 0)
    lines = ["  ".join(pad(headers[i], widths[i]) for i in range(cols))]
    lines.append("  ".join("-" * widths[i] for i in range(cols)))
    for r in rows:
        lines.append("  ".join(pad(r[i] if i < len(r) else "", widths[i]) for i in range(cols)))
    return "\n".join(lines)


def nearest_series(value: float, series: list[int]) -> float:
    """把 value 规整到最近的 E 系列值（按 10 的幂缩放）。"""
    if value <= 0:
        return value
    exp = math.floor(math.log10(value)) - 2  # 使尾数落在 100..999
    base = value / (10 ** exp)
    candidates = series + [series[0] * 10]
    best = min(candidates, key=lambda m: abs(m - base))
    return best * (10 ** exp)


def round_up_series(value: float, series: list[int]) -> float:
    """向上取到不小于 value 的最小 E 系列值。"""
    if value <= 0:
        return value
    exp = math.floor(math.log10(value)) - 2
    base = value / (10 ** exp)
    for m in series:
        if m >= base - 1e-9:
            return m * (10 ** exp)
    return series[0] * (10 ** (exp + 1))


def _finite(o: Any) -> Any:
    """把非有限浮点数（inf/nan）转为 None，保证输出是严格合法 JSON。"""
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: _finite(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_finite(v) for v in o]
    return o


def eng(x: float, unit: str = "") -> str:
    if x is None:
        return "-"
    if x == 0:
        return f"0 {unit}".strip()
    prefixes = [(1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p")]
    ax = abs(x)
    for scale, p in prefixes:
        if ax >= scale:
            return f"{x/scale:.4g} {p}{unit}".strip()
    return f"{x:.3e} {unit}".strip()


def add_check(checks: list[dict], status: str, item: str, detail: str) -> None:
    checks.append({"status": status, "item": item, "detail": detail})


def get_cfg(args: argparse.Namespace) -> dict:
    cfg: dict[str, Any] = {}
    if args.design:
        try:
            cfg = json.loads(Path(args.design).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            raise SystemExit(f"读取设计文件失败 {exc}")
        if not isinstance(cfg, dict):
            raise SystemExit("设计文件必须为 JSON 对象")
    for k, v in vars(args).items():
        if k in ("design", "json_out"):
            continue
        if v is not None:
            cfg[k] = v
    if "fsw_khz" in cfg:
        cfg.setdefault("fsw", cfg.pop("fsw_khz"))
    return cfg


def design_smps(cfg: dict) -> dict:
    topo = cfg["topology"]
    vin = float(cfg["vin"])
    vout = float(cfg["vout"])
    iout = float(cfg["iout"])
    fsw_khz = float(cfg.get("fsw", cfg.get("fsw_khz", 500)))
    fsw = fsw_khz * 1e3
    r_target = float(cfg.get("ripple_ratio", 0.3))
    eff = float(cfg.get("eff", 0.9))
    vf = float(cfg.get("diode_vf", 0.0))
    esr = float(cfg.get("esr_mohm", 5.0)) * 1e-3
    checks: list[dict] = []
    rows: list[list[str]] = []
    notes: list[str] = []

    if vin <= 0 or vout <= 0 or iout <= 0 or fsw <= 0:
        raise SystemExit("vin/vout/iout/fsw 必须为正数")
    if r_target <= 0:
        raise SystemExit("ripple_ratio 必须 > 0")
    if esr < 0:
        raise SystemExit("esr_mohm 不能为负")

    # CCM 初算。Boost/IBB 的效率为扣除显式 Vf 后的剩余效率，避免重复计损。
    if topo == "buck":
        D = (vout + vf) / (vin + vf)
        il_avg = iout
    elif topo in ("boost", "ibb"):
        D = (1 - vin * eff / (vout + vf) if topo == "boost"
             else (vout + vf) / (vin * eff + vout + vf))
        il_avg = iout / (1 - D)
        notes.append(f"η={eff:g}，Vf={vf:g} V。若效率已含整流损耗，设 Vf=0。用 CCM 初估，另查尖峰和耐压。")
    else:
        raise SystemExit(f"未知 topology: {topo}")
    if not 0 < D < 1:
        raise SystemExit("占空比超出 (0,1)，请核对拓扑与单位")
    if D > 0.5:
        add_check(checks, "warn", "占空比", f"D = {D:.3f} > 0.5：峰值电流模式需检查斜坡补偿")
    else:
        add_check(checks, "ok", "占空比", f"D = {D:.4f}")
    ton_ns, toff_ns = D * 1e9 / fsw, (1 - D) * 1e9 / fsw
    for key, width, tag in (("ton_min_ns", ton_ns, "导通"), ("toff_min_ns", toff_ns, "关断")):
        if key in cfg:
            limit = float(cfg[key])
            add_check(checks, "fail" if width < limit else "ok", "最小" + tag + "时间",
                      f"需求 {width:.3f} ns，器件下限 {limit:g} ns（固定频率）")

    # --- 电感 ---
    if topo == "buck":
        l_req = (vin - vout) * D / (r_target * iout * fsw)
    elif topo == "boost":
        l_req = vin * D / (r_target * il_avg * fsw)
    else:
        l_req = vin * D / (r_target * il_avg * fsw)

    l_user = cfg.get("l_uh")
    if l_user is not None:
        if float(l_user) <= 0:
            raise SystemExit("l_uh 必须 > 0")
        L = float(l_user) * 1e-6
    else:
        L = round_up_series(l_req, E24)
        notes.append(f"电感未指定，按纹波比 {r_target:.2g} 需求 {eng(l_req, 'H')} 向上取 E24 标准值 {eng(L, 'H')}")
    if topo == "buck":
        d_il = (vin - vout) * D / (L * fsw)
    else:
        d_il = vin * D / (L * fsw)
    ripple_ratio = d_il / (iout if topo == "buck" else il_avg)
    ipk = il_avg + d_il / 2.0
    ivalley = il_avg - d_il / 2.0
    irms = math.sqrt(il_avg ** 2 + d_il ** 2 / 12.0)

    if ripple_ratio > 0.5:
        add_check(checks, "warn", "电感纹波比", f"ΔIL/I = {ripple_ratio:.3f} (>0.5)，纹波/峰值电流偏大")
    elif ripple_ratio < 0.1:
        add_check(checks, "warn", "电感纹波比", f"ΔIL/I = {ripple_ratio:.3f} (<0.1)，电感偏大/响应可能慢")
    else:
        add_check(checks, "ok", "电感纹波比", f"ΔIL/I = {ripple_ratio:.3f} (目标 {r_target:.2g})")

    # DCM 边界与轻载提示
    if topo == "buck":
        iout_crit = d_il / 2.0
    else:
        iout_crit = d_il / 2.0 * (1.0 - D)
    if iout <= iout_crit:
        add_check(checks, "warn", "CCM/DCM", f"负载 {iout:g} A ≤ 临界电流 {iout_crit:.3g} A：CCM 假设待核实，需确认控制模式（FPWM/PFM）与环路")
    else:
        add_check(checks, "ok", "CCM/DCM", f"临界电流 {iout_crit:.3g} A，额定负载处于 CCM")

    # 脉冲电流的均方值减去直流分量平方，含三角纹波方差。
    i_sw_rms, i_rect_rms = irms * math.sqrt(D), irms * math.sqrt(1 - D)
    v_sw = {"buck": vin + vf, "boost": vout + vf, "ibb": vin + vout + vf}[topo]
    var = d_il ** 2 / 12
    cin_rms = math.sqrt(var if topo == "boost" else il_avg ** 2 * D * (1 - D) + D * var)
    cout_rms = math.sqrt(var if topo == "buck" else iout ** 2 * D / (1 - D) + (1 - D) * var)
    if "ilim_min" in cfg:
        limit = float(cfg["ilim_min"])
        add_check(checks, "fail" if ipk >= limit else "ok", "峰值限流",
                  f"稳态峰值 {ipk:.4g} A，保证的最小峰值限流 {limit:g} A，余量 {limit-ipk:.4g} A")
    if "ilim_max" in cfg and "isat" in cfg:
        margin = float(cfg["isat"]) - float(cfg["ilim_max"])
        add_check(checks, "fail" if margin < 0 else "ok", "限流与饱和",
                  f"Isat − 最大峰值限流 = {margin:.4g} A，另核对限流延迟过冲、温度和偏置曲线")

    # --- 输出电容 / 纹波 / 瞬态 Droop 需求 ---
    ripple_mv = cfg.get("ripple_mv")
    c_user = cfg.get("cout_uf")
    step_a = cfg.get("step_a")
    dv_budget_mv = cfg.get("dv_tran_mv")
    fc_khz = cfg.get("fc_khz")
    fc = float(fc_khz) * 1e3 if fc_khz else fsw / 10.0
    vin_slew = float(cfg["vin_min"]) if cfg.get("vin_min") else vin
    if topo == "buck":
        slope = max((vin_slew - vout), 1e-6) / L  # A/s
    else:
        slope = vin / L
    if topo == "buck":
        coeff_cap = d_il / (8.0 * fsw)  # ΔV_cap = coeff_cap / C
    else:
        coeff_cap = iout * D / fsw
    # TI SLVA372D §7、SLVA721A 表 3。关断换流时输出支路电流从零跃至 Ipk。
    esr_drop = (d_il if topo == "buck" else ipk) * esr
    if topo != "buck" and ivalley < iout:
        # 关断后段二极管电流低于 Iout，补计额外的三角形电荷缺口。
        coeff_cap += (1 - D) * (iout - ivalley) ** 2 / (2 * d_il * fsw)
    if topo != "buck" and step_a:
        add_check(checks, "warn", "瞬态模型", "Boost/IBB 仅给电荷量级，未计 RHP 零点和关断供能窗口，需开关仿真。")
    if step_a and "fc_khz" not in cfg:
        notes.append(f"未给 fc，按 fsw/10={fc/1e3:g} kHz 初估，需复核实际带宽。")

    cout_uf = None
    c_req = None
    c_req_tran = None
    ripple = None
    droop = None
    if ripple_mv is not None:
        budget = float(ripple_mv) * 1e-3
        if esr_drop >= budget:
            add_check(checks, "fail", "输出纹波(ESR)", f"ESR 纹波 {esr_drop*1e3:.2f} mV ≥ 预算 {float(ripple_mv):g} mV：需更低 ESR / 多颗并联")
            c_req = None
        else:
            c_req = coeff_cap / (budget - esr_drop)
            add_check(checks, "ok", "输出电容需求(纹波)", f"C_out ≥ {eng(c_req, 'F')}（ESR 项 {esr_drop*1e3:.2f} mV 已占预算 {esr_drop/budget*100:.0f}%）")

    t_slew = None
    if step_a:
        step_a = float(step_a)
        t_slew = step_a / slope
        # 未给瞬态预算时，按 5%·Vout 的常用工程参考值反算输出电容（在报告中明确标注为参考值）
        budget_tran_mv = float(dv_budget_mv) if dv_budget_mv is not None else 0.05 * vout * 1e3
        tran_note = "" if dv_budget_mv is not None else f"（未给 --dv-tran-mv，按 5%·Vout = {budget_tran_mv:.3g} mV 参考）"
        b_t = budget_tran_mv * 1e-3
        dv_esr_t = step_a * esr
        if dv_esr_t >= b_t:
            add_check(
                checks,
                "fail" if dv_budget_mv is not None else "warn",
                "输出电容需求(瞬态)",
                f"ΔI·ESR = {dv_esr_t*1e3:.1f} mV ≥ 瞬态预算 {budget_tran_mv:g} mV{tran_note}：ESR 过大，需多颗并联/降 ESR",
            )
        else:
            k_q = step_a * max(1.0 / (2 * math.pi * fc), 0.5 * t_slew)  # A·s
            c_req_tran = k_q / (b_t - dv_esr_t)
            add_check(
                checks,
                "ok",
                "输出电容需求(瞬态)",
                f"C_out ≥ {eng(c_req_tran, 'F')}（按 ΔI={step_a:g} A, fc={fc/1e3:g} kHz, 预算 {budget_tran_mv:g} mV{tran_note} 反算）",
            )

    req_candidates = [c for c in (c_req, c_req_tran) if c]
    if c_user is not None:
        # 区分计算出的容量门槛与实际配置是否满足。
        for check in checks:
            need = {"输出电容需求(纹波)": c_req, "输出电容需求(瞬态)": c_req_tran}.get(check["item"])
            if need is not None:
                check["detail"] += f"，给定有效值 {float(c_user):g} µF"
                if float(c_user) * 1e-6 < need * (1 - 1e-12):
                    check["status"] = "fail" if "纹波" in check["item"] or dv_budget_mv is not None else "warn"
        cout_uf = float(c_user)
    elif req_candidates:
        cout_uf = round_up_series(max(req_candidates), E24) * 1e6
        notes.append(f"输出电容未指定，按纹波/瞬态需求反算并向上取 E24 标准值 {cout_uf:g} µF")
    else:
        cout_uf = 47.0
        notes.append("47 µF 为未给容量且无法反算时的占位值，须按芯片稳定范围和有效容量选取。")
    C = cout_uf * 1e-6
    ripple = coeff_cap / C + esr_drop
    if ripple_mv is not None:
        budget = float(ripple_mv) * 1e-3
        if ripple > budget * (1 + 1e-12):
            add_check(checks, "fail", "输出纹波", f"ΔVpp = {ripple*1e3:.2f} mV > 预算 {float(ripple_mv):g} mV（C={cout_uf:g} µF）")
        else:
            add_check(checks, "ok", "输出纹波", f"ΔVpp ≈ {ripple*1e3:.2f} mV ≤ 预算 {float(ripple_mv):g} mV（C={cout_uf:g} µF）")

    # --- 电感饱和电流 ---
    isat_req = ipk * 1.3
    isat = cfg.get("isat")
    if isat is not None:
        ratio = float(isat) / ipk if ipk > 0 else 0
        if ratio >= 1.3:
            add_check(checks, "ok", "电感饱和电流", f"Isat {float(isat):g} A / Ipk {ipk:.3g} A = {ratio:.2f} (≥1.3)")
        elif ratio >= 1.15:
            add_check(checks, "warn", "电感饱和电流", f"Isat/Ipk = {ratio:.2f} (建议 ≥1.3，最低 ≥1.15)")
        else:
            add_check(checks, "fail", "电感饱和电流", f"Isat {float(isat):g} A / Ipk {ipk:.3g} A = {ratio:.2f} (<1.15，有饱和风险)")
    else:
        notes.append(f"未指定 Isat，无法验证饱和裕量。请按选型表的最大需求复核限流与温升。")

    # --- 瞬态 Droop 估算 ---
    if step_a:
        dv_esr = step_a * esr
        dv_charge = step_a / (2 * math.pi * fc * C) if C > 0 else float("inf")
        dv_slew = (0.5 * step_a * t_slew) / C if C > 0 else float("inf")
        droop = dv_esr + max(dv_charge, dv_slew)
        detail = (
            f"ΔV ≈ ESR {dv_esr*1e3:.1f} + max(电荷 {dv_charge*1e3:.1f}, 斜率 {dv_slew*1e3:.1f}) = {droop*1e3:.1f} mV "
            f"(ΔI={step_a:g} A, fc={fc/1e3:g} kHz, C={cout_uf:g} µF)"
        )
        if dv_budget_mv is not None:
            b = float(dv_budget_mv) * 1e-3
            if droop > b * (1 + 1e-12):
                add_check(checks, "fail", "负载阶跃 Droop", detail + f" > 预算 {float(dv_budget_mv):g} mV")
            else:
                add_check(checks, "ok", "负载阶跃 Droop", detail + f" ≤ 预算 {float(dv_budget_mv):g} mV")
        else:
            ref_budget_mv = 0.05 * vout * 1e3
            b = ref_budget_mv * 1e-3
            tag = f"（未给 --dv-tran-mv，按 5%·Vout = {ref_budget_mv:.3g} mV 参考）"
            if droop > b:
                add_check(checks, "warn", "负载阶跃 Droop(估计)", detail + f" > 参考值 {ref_budget_mv:g} mV" + tag)
            else:
                add_check(checks, "ok", "负载阶跃 Droop(估计)", detail + f" ≤ 参考值 {ref_budget_mv:g} mV" + tag)

    # --- 反馈分压 ---
    vref = float(cfg.get("vref", 0.8))
    rbot_k = float(cfg.get("rbot_kohm", 10.0))
    if topo == "ibb":
        notes.append("分压仅适用以负输出为本地地、FB 检测正幅值的浮地 Buck。专用负反馈脚须重算，勿照抄。")
    if "vref" not in cfg:
        notes.append("分压假设 Vref=0.8 V，固定输出或不同反馈结构请忽略。")
    rtop_ideal = rbot_k * (vout / vref - 1.0)
    rtop_std = nearest_series(rtop_ideal, E96)
    vout_set = vref * (1.0 + rtop_std / rbot_k)
    verr = (vout_set - vout) / vout * 100.0
    if rtop_ideal < 0:
        rtop_std = vout_set = None
        add_check(checks, "warn", "反馈分压", "Vref > Vout，常规分压不可实现，请确认基准或反馈接法。")
    elif abs(verr) <= 1.0:
        add_check(checks, "ok", "反馈分压", f"Rbot={rbot_k:g}kΩ, Rtop={rtop_std:g}kΩ(E96) → {vout_set:.4g} V ({verr:+.2f}%)")
    elif abs(verr) <= 2.0:
        add_check(checks, "warn", "反馈分压", f"E96 取整误差 {verr:+.2f}%（可并联/改 Rbot 改善）")
    else:
        add_check(checks, "fail", "反馈分压", f"E96 取整误差 {verr:+.2f}% 过大，建议调整 Rbot 或使用 0.1% 精度/并联调阻")

    # --- 热（可选，给定 --ploss-w） ---
    tj = None
    if cfg.get("ploss_w") is not None and cfg.get("rth_ja") is not None:
        ta = float(cfg.get("ta_c", 25.0))
        tjmax = float(cfg.get("tj_max", 125.0))
        tj = ta + float(cfg["ploss_w"]) * float(cfg["rth_ja"])
        margin = tjmax - tj
        if tj > tjmax:
            add_check(checks, "fail", "结温", f"Tj {tj:.1f} °C > Tj_max {tjmax:g} °C")
        elif margin < 10:
            add_check(checks, "warn", "结温", f"Tj {tj:.1f} °C，距 Tj_max 仅 {margin:.1f} °C")
        else:
            add_check(checks, "ok", "结温", f"Tj {tj:.1f} °C，余量 {margin:.1f} °C")

    # 选型建议
    recs = {
        "l_uh": L * 1e6,
        "l_req_uh": l_req * 1e6,
        "isat_req_a": isat_req,
        "isat_meets_steady_target": isat is not None and float(isat) >= isat_req,
        "irms_a": irms,
        "i_sw_rms_a": i_sw_rms,
        "i_rect_rms_a": i_rect_rms,
        "v_sw": v_sw,
        "cin_rms_a": cin_rms,
        "cout_rms_a": cout_rms,
        "cout_uf": cout_uf,
        "cout_req_uf": (c_req * 1e6) if c_req is not None else None,
        "cout_req_tran_uf": (c_req_tran * 1e6) if c_req_tran is not None else None,
        "cout_vrating_min": math.ceil(vout * 1.5),
        "cin_vrating_min": math.ceil(vin * 1.5),
        "rtop_k": rtop_std,
        "rbot_k": rbot_k,
        "vout_set": vout_set,
    }

    rows = [
        ["拓扑", "-", topo],
        ["占空比 D", "buck: (Vo+Vf)/(Vin+Vf)；boost: 1−Vin·η/(Vo+Vf)；ibb: (Vo+Vf)/(Vin·η+Vo+Vf)", f"{D:.4f}"],
        ["输出/电感平均电流", "Iout（buck）/ I_L（boost,ibb）", f"{il_avg:.4g} A (Iout={iout:g} A)"],
        ["电感量 L", "按纹波比 r 计算", f"{eng(L, 'H')}（需求 {eng(l_req, 'H')}）"],
        ["电感纹波 ΔIL", "buck: (Vin−Vout)D/(L·fsw)；boost/ibb: Vin·D/(L·fsw)", f"{d_il:.4g} A（{ripple_ratio*100:.1f}%）"],
        ["峰值/谷值电流", "I_L ± ΔIL/2", f"{ipk:.4g} / {ivalley:.4g} A"],
        ["电感有效值 Irms", "√(I_L² + ΔIL²/12)", f"{irms:.4g} A"],
        ["开关/整流有效值", "Irms·√D / Irms·√(1−D)", f"{i_sw_rms:.4g} / {i_rect_rms:.4g} A"],
        ["开关电压应力", "buck: Vin+Vf；boost: Vout+Vf；ibb: Vin+Vout+Vf", f"{v_sw:g} V"],
        ["输入电容 RMS", "见参考文档", f"{cin_rms:.4g} A"],
        ["输出电容 RMS", "见参考文档", f"{cout_rms:.4g} A"],
        ["输出电容 Cout", "按纹波预算反算/给定", f"{cout_uf:.4g} µF" + (f"（需求 {c_req*1e6:.3g} µF）" if c_req else "")],
        ["输出纹波 ΔVpp", "ΔIL/(8fswC)+ΔIL·ESR（buck）；Q/C+Ipk·ESR（boost/ibb）", (f"{ripple*1e3:.2f} mV" if ripple is not None else "未给纹波预算")],
        ["饱和电流需求", "Ipk × 1.3", f"≥ {isat_req:.4g} A"],
        ["反馈分压", "Vout=Vref(1+Rtop/Rbot)", f"Rtop={rtop_std:g} kΩ, Rbot={rbot_k:g} kΩ → {vout_set:.4g} V ({verr:+.2f}%)" if rtop_std is not None else "待核对反馈结构"],
    ]
    if droop is not None:
        rows.append(["负载阶跃 Droop 估计", "ΔI·ESR + max(ΔI/(2πfcC), ½ΔI·t_slew/C)", f"{droop*1e3:.1f} mV"])

    return {
        "tool": "smps_design",
        "schema_version": "1.0",
        "topology": topo,
        "assumptions": {"eff": eff if topo != "buck" else None, "diode_vf": vf,
                        "esr_mohm": esr * 1000, "vref": vref, "fc_khz": fc/1000 if step_a else None,
                        "cout_placeholder": not req_candidates and c_user is None},
        "inputs": cfg,
        "rows": rows,
        "recommendations": recs,
        "checks": checks,
        "notes": notes,
        "D": D,
        "L_H": L,
        "delta_i": d_il,
        "i_peak": ipk,
        "i_rms": irms,
        "cout_uf": cout_uf,
        "ripple_v": ripple,
        "droop_v": droop,
        "result": {
            "D": D,
            "fsw_khz": fsw_khz,
            "il_avg_a": il_avg,
            "iout_crit_a": iout_crit,
            "ton_ns": ton_ns,
            "toff_ns": toff_ns,
            "ripple_esr_mv": esr_drop * 1e3,
            "ripple_cap_mv": coeff_cap / C * 1e3,
            "L_uh": L * 1e6,
            "delta_i_a": d_il,
            "ripple_ratio": ripple_ratio,
            "i_peak_a": ipk,
            "i_valley_a": ivalley,
            "i_rms_a": irms,
            "i_sw_rms_a": i_sw_rms,
            "i_rect_rms_a": i_rect_rms,
            "v_sw_v": v_sw,
            "cin_rms_a": cin_rms,
            "cout_rms_a": cout_rms,
            "cout_uf": cout_uf,
            "ripple_mv": (ripple * 1e3) if ripple is not None else None,
            "droop_mv": (droop * 1e3) if droop is not None else None,
            "isat_req_a": isat_req,
            "rtop_kohm": rtop_std,
            "rbot_kohm": rbot_k,
            "vout_set_v": vout_set,
        },
    }


def design_ldo(cfg: dict) -> dict:
    vin = float(cfg["vin"])
    vout = float(cfg["vout"])
    iout = float(cfg["iout"])
    iq = float(cfg.get("iq_ma", 0.05)) / 1000.0
    rth = cfg.get("rth_ja")
    ta = float(cfg.get("ta_c", 25.0))
    tj_max = float(cfg.get("tj_max", 125.0))
    dropout_mv = float(cfg.get("dropout_mv", 200.0))
    vin_min = float(cfg["vin_min"]) if cfg.get("vin_min") else vin
    checks: list[dict] = []

    if vout >= vin_min:
        add_check(checks, "fail", "拓扑可行性", f"Vout {vout} V ≥ Vin_min {vin_min} V，LDO 无法稳压")
    headroom = vin_min - vout
    if headroom * 1e3 + 1e-9 < dropout_mv:
        add_check(checks, "fail", "压差(dropout)", f"Vin_min−Vout = {headroom*1e3:.0f} mV < dropout {dropout_mv:g} mV")
    else:
        add_check(checks, "ok", "压差(dropout)", f"Vin_min−Vout = {headroom*1e3:.0f} mV ≥ {dropout_mv:g} mV")

    vin_hot = float(cfg.get("vin_max", vin))
    ploss = (vin_hot - vout) * iout + vin_hot * iq
    eff = vout * iout / (vin * (iout + iq))
    iout_thermal = None
    tj = None
    if rth is not None:
        tj = ta + ploss * float(rth)
        margin = tj_max - tj
        if tj > tj_max:
            add_check(checks, "fail", "结温", f"Tj {tj:.1f} °C > Tj_max {tj_max:g} °C（Ploss {ploss:.3g} W, RθJA {float(rth):g} °C/W）")
        elif margin < 10:
            add_check(checks, "warn", "结温", f"Tj {tj:.1f} °C，距 Tj_max 仅 {margin:.1f} °C")
        else:
            add_check(checks, "ok", "结温", f"Tj {tj:.1f} °C，余量 {margin:.1f} °C")
        iout_thermal = max(0, ((tj_max - ta) / float(rth) - vin_hot * iq) / (vin_hot - vout))
        add_check(checks, "fail" if iout > iout_thermal + 1e-12 else "ok", "热限制电流", f"该封装/散热下理论最大 Iout ≈ {iout_thermal:.3g} A")
    if ploss > 0.5:
        add_check(checks, "warn", "效率/拓扑提醒", f"LDO 损耗 {ploss:.3g} W 较大（η={eff*100:.0f}%），评估改用 Buck 或降低 Vin−Vout")
    else:
        add_check(checks, "ok", "效率", f"η ≈ {eff*100:.1f}%")

    rows = [
        ["拓扑", "-", "LDO"],
        ["功耗", "(Vin_max−Vout)·Iout + Vin_max·Iq", f"{ploss:.4g} W"],
        ["效率", "标称 Vout·Iout/[Vin·(Iout+Iq)]", f"{eff*100:.1f}%"],
        ["压差余量", "Vin_min − Vout", f"{headroom*1e3:.0f} mV"],
        ["结温", "Ta + Ploss·RθJA", (f"{tj:.1f} °C" if tj is not None else "未给 --rth-ja")],
        ["输入端电容", "按 datasheet 推荐（常见 1–10 µF）", "待 datasheet"],
        ["输出端电容", "注意 ESR/容值稳定范围", "待 datasheet"],
        ["噪声/PSRR", "核对 PSRR 曲线与输出噪声", "待 datasheet"],
    ]
    recs = {
        "ploss_w": ploss,
        "efficiency": eff,
        "headroom_mv": headroom * 1e3,
        "tj": tj,
        "iout_max_thermal": iout_thermal,
        "vin_hot_v": vin_hot,
    }
    return {
        "tool": "smps_design",
        "schema_version": "1.0",
        "topology": "ldo",
        "inputs": cfg,
        "rows": rows,
        "recommendations": recs,
        "checks": checks,
        "notes": [f"热估算取 {vin_hot:g} V，压差取 {vin_min:g} V，效率取 {vin:g} V。"
                  f"Iq={iq*1e3:g} mA，dropout={dropout_mv:g} mV，未指定时为示意值。"],
        "result": dict(recs),
    }


def render(res: dict) -> str:
    out: list[str] = []
    topo = res["topology"].upper()
    out.append("=" * 78)
    out.append(f"开关电源 / LDO 设计计算  |  拓扑: {topo}")
    out.append("=" * 78)
    inp = res["inputs"]
    pretty = ", ".join(f"{k}={v}" for k, v in inp.items())
    out.append(f"\n[0] 输入参数: {pretty}")

    out.append("\n[1] 计算结果")
    out.append(table(["项目", "公式/说明", "结果"], res["rows"]))

    if res.get("corners"):
        out.append("\n[输入角点] 同一套元件")
        out.append(table(["Vin/V", "D", "Ipk/A", "纹波/mV", "跌落/mV", "ton/ns", "toff/ns"],
                         [[f"{c[k]:.5g}" if c[k] is not None else "-" for k in
                           ("vin", "D", "i_peak_a", "ripple_mv", "droop_mv", "ton_ns", "toff_ns")]
                          for c in res["corners"]]))
    if res["topology"] != "ldo" and res["recommendations"]:
        r = res["recommendations"]
        out.append("\n[2] 选型需求建议（待结合 datasheet 规格书确认）")
        c_req_txt = f"纹波需求 {r['cout_req_uf']:.3g} µF" if r.get("cout_req_uf") is not None else ""
        c_tran_txt = f"瞬态需求 {r['cout_req_tran_uf']:.3g} µF" if r.get("cout_req_tran_uf") is not None else ""
        c_note = "；".join(x for x in [c_req_txt, c_tran_txt] if x) or "未给需求预算"
        rec_rows = [
            ["电感 L", f"需求 ≥ {eng(r['l_req_uh']*1e-6, 'H')}；选定 {eng(res['L_H'], 'H')}"],
            ["电感 Isat", f"≥ {r['isat_req_a']:.3g} A（Ipk×1.3，且覆盖限流峰值）"],
            ["电感 Irms", f"≥ {r['irms_a']:.3g} A（留温升余量）"],
            ["输入电容 RMS", f"≥ {r['cin_rms_a']:.3g} A（耐压 ≥ {r['cin_vrating_min']} V）"],
            ["输出电容", f"选定 {res['cout_uf']:.4g} µF（有效容值；{c_note}；耐压 ≥ {r['cout_vrating_min']} V，RMS ≥ {r['cout_rms_a']:.3g} A）"],
            ["开关管", f"I ≥ {r['isat_req_a']/1.3:.3g} A, Vds ≥ {r['v_sw']:g} V（留 20–30% 余量）"],
            ["整流管(异步)", f"I ≥ {r['isat_req_a']/1.3:.3g} A, Vr ≥ {r['v_sw']:g} V"],
            ["反馈分压", f"Rtop={r['rtop_k']:g} kΩ, Rbot={r['rbot_k']:g} kΩ（{r['vout_set']:.4g} V）" if r["rtop_k"] is not None else "待核对反馈结构"],
        ]
        out.append(table(["元件", "需求/建议"], rec_rows))
    if res.get("notes"):
        out.append("\n说明: " + "；".join(res["notes"]))

    out.append("\n[3] 设计检查")
    rows = [[c["status"].upper(), c["item"], c["detail"]] for c in res["checks"]]
    out.append(table(["状态", "检查项", "说明"], rows))
    overall = "FAIL" if any(c["status"] == "fail" for c in res["checks"]) else ("WARN" if any(c["status"] == "warn" for c in res["checks"]) else "PASS")
    res["overall"] = overall
    out.append("\n" + "=" * 78)
    out.append(f"总体结论: {overall}   (一阶估算；请以 datasheet、仿真与实测复核)")
    out.append("=" * 78)
    return "\n".join(out)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="开关电源/LDO 元件计算与检查")
    ap.add_argument("--design", help="JSON 设计文件（字段同 CLI 参数名，可用下划线）")
    ap.add_argument("--topology", choices=["buck", "boost", "ibb", "ldo"])
    ap.add_argument("--vin", type=float, help="输入电压 V（LDO 可用 --vin-min 给最低输入）")
    ap.add_argument("--vin-min", dest="vin_min", type=float, help="最低输入电压 V")
    ap.add_argument("--vin-max", dest="vin_max", type=float)
    ap.add_argument("--vout", type=float, help="输出电压 V（IBB 输入幅值）")
    ap.add_argument("--iout", type=float, help="输出电流 A")
    ap.add_argument("--fsw", dest="fsw", type=float, help="开关频率 kHz")
    ap.add_argument("--ripple-ratio", dest="ripple_ratio", type=float, help="目标电感纹波比 ΔIL/I（默认 0.3）")
    ap.add_argument("--l-uh", dest="l_uh", type=float, help="选定电感量 µH（不给则按纹波比计算）")
    ap.add_argument("--isat", type=float, help="选定电感饱和电流 A")
    ap.add_argument("--ripple-mv", dest="ripple_mv", type=float, help="输出纹波预算 mV")
    ap.add_argument("--esr-mohm", dest="esr_mohm", type=float, help="输出电容 ESR mΩ（默认 5）")
    ap.add_argument("--cout-uf", dest="cout_uf", type=float, help="输出电容 µF（有效值；不给则按纹波需求取标准值）")
    ap.add_argument("--eff", type=float, help="效率估计（boost/IBB 折算剩余损耗，若已含 Vf 请设 Vf=0，默认 0.9）")
    ap.add_argument("--diode-vf", dest="diode_vf", type=float, help="非同步整流二极管压降 V（可选）")
    ap.add_argument("--step-a", dest="step_a", type=float, help="负载阶跃 ΔI（A）")
    ap.add_argument("--dv-tran-mv", dest="dv_tran_mv", type=float, help="瞬态电压预算 mV")
    ap.add_argument("--fc-khz", dest="fc_khz", type=float, help="环路穿越频率 kHz（默认 fsw/10）")
    ap.add_argument("--vref", type=float, help="反馈基准电压 V（默认 0.8）")
    ap.add_argument("--rbot-kohm", dest="rbot_kohm", type=float, help="反馈下电阻 kΩ（默认 10）")
    ap.add_argument("--ploss-w", dest="ploss_w", type=float, help="已知总损耗 W（用于热检查）")
    ap.add_argument("--rth-ja", dest="rth_ja", type=float, help="封装热阻 °C/W")
    ap.add_argument("--ta-c", "--ta", dest="ta_c", type=float, help="环境温度 °C（默认 25）")
    ap.add_argument("--tj-max", dest="tj_max", type=float, help="最高结温 °C（默认 125）")
    ap.add_argument("--iq-ma", dest="iq_ma", type=float, help="静态电流 mA（LDO 默认 0.05）")
    ap.add_argument("--dropout-mv", dest="dropout_mv", type=float, help="LDO 压差 mV（默认 200）")
    ap.add_argument("--ton-min-ns", type=float, help="器件最小导通时间 ns")
    ap.add_argument("--toff-min-ns", type=float, help="器件最小关断时间 ns")
    ap.add_argument("--ilim-min", type=float, help="峰值限流保证下限 A，不适用谷值限流")
    ap.add_argument("--ilim-max", type=float, help="峰值限流上限 A，与 Isat 比较")
    ap.add_argument("--json", dest="json_out", help="结果输出 JSON 文件")
    return ap


def calculate(cfg: dict) -> dict:
    """同一组 L/C 在最低、标称和最高 Vin 下复算，返回标称结果与各角点。"""
    cfg = dict(cfg)
    known = {a.dest for a in build_parser()._actions} - {"help", "design", "json_out"}
    for k, v in cfg.items():
        if k not in known:
            raise SystemExit(f"未知设计字段 {k}，请检查拼写和单位")
        if k == "topology":
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise SystemExit(f"{k} 必须为有限数值")
        if k in ("ta_c", "tj_max"):
            continue
        zero_ok = k in ("esr_mohm", "diode_vf", "iq_ma", "dropout_mv", "ploss_w")
        if v < 0 or (v == 0 and not zero_ok):
            raise SystemExit(f"{k} 超出有效范围")
    if cfg.get("eff", 1) > 1:
        raise SystemExit("eff 请使用 (0,1] 小数")
    if cfg.get("ilim_min", 0) > cfg.get("ilim_max", math.inf):
        raise SystemExit("ilim_min 不能大于 ilim_max")
    if "dv_tran_mv" in cfg and "step_a" not in cfg:
        raise SystemExit("给出瞬态预算时需要 step_a")
    nom, vo, topo = cfg["vin"], cfg["vout"], cfg["topology"]
    lo, hi = cfg.get("vin_min", nom), cfg.get("vin_max", nom)
    if not lo <= nom <= hi:
        raise SystemExit("需满足 vin_min ≤ vin ≤ vin_max")
    if (topo in ("buck", "ldo") and lo <= vo) or (topo == "boost" and hi >= vo):
        reason = f"{topo} 无法覆盖 Vin={lo:g}…{hi:g} V 至 {vo:g} V，检查升降压或旁路需求"
        return dict(tool="smps_design", schema_version="1.0", topology=topo, inputs=cfg,
                    checks=[dict(status="fail", item="拓扑可行性", detail=reason)],
                    notes=[], rows=[], result={}, recommendations={}, corners=[], overall="FAIL")
    if topo == "ldo":
        res = design_ldo(cfg)
    else:
        cfg.setdefault("fsw", 500)
        points = sorted(set((lo, nom, hi)))
        if len(points) == 1:
            res = design_smps(cfg)
        else:
            def evaluate(v, **overrides):
                local = dict(cfg, vin=v, **overrides)
                local.pop("vin_min", None)
                local.pop("vin_max", None)
                return design_smps(local)
            inductance = cfg.get("l_uh") or max(evaluate(v)["result"]["L_uh"] for v in points)
            cap = cfg.get("cout_uf") or max(evaluate(v, l_uh=inductance)["cout_uf"] for v in points)
            runs = [evaluate(v, l_uh=inductance, cout_uf=cap) for v in points]
            res = runs[points.index(nom)]
            res["inputs"] = cfg
            if not any(k in cfg for k in ("cout_uf", "ripple_mv", "step_a")):
                res["assumptions"]["cout_placeholder"] = True
                res["notes"].append("Cout=47 µF 仅为占位值，暂不据此判断纹波是否满足。")
            res["notes"].append("角点共用 L 和有效 Cout。主表为标称值，选型须查看各点最大应力。只查离散点。")
            res["corners"] = [dict(vin=v, **r["result"], checks=list(r["checks"])) for v, r in zip(points, runs)]
            for v, r in zip(points, runs):
                if v != nom:
                    for c in r["checks"]:
                        if c["status"] != "ok":
                            add_check(res["checks"], c["status"], c["item"], f"[Vin={v:g} V] " + c["detail"])
            res["recommendations"]["isat_meets_steady_target"] = all(r["recommendations"]["isat_meets_steady_target"] for r in runs)
            for k in ("cin_vrating_min", "v_sw", "isat_req_a", "irms_a", "cin_rms_a", "cout_rms_a",
                      "i_sw_rms_a", "i_rect_rms_a", "l_req_uh", "cout_req_uf", "cout_req_tran_uf"):
                res["recommendations"][k] = max((r["recommendations"][k] for r in runs
                                                 if r["recommendations"][k] is not None), default=None)
    res["overall"] = ("FAIL" if any(c["status"] == "fail" for c in res["checks"]) else
                      "WARN" if any(c["status"] == "warn" for c in res["checks"]) else "PASS")
    return res


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.design and args.json_out and Path(args.design).resolve() == Path(args.json_out).resolve():
        ap.error("输入配置与结果文件不能相同")
    cfg = get_cfg(args)
    if not cfg.get("topology"):
        ap.error("需要 --topology 或在 --design JSON 中给出 topology")
    for k in ("vin", "vout", "iout"):
        if cfg.get(k) is None:
            ap.error(f"需要 --{k}")
    res = calculate(cfg)
    print(render(res))
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(_finite(res), ensure_ascii=False, indent=2, allow_nan=False, default=lambda o: float(o) if hasattr(o, "real") else str(o)), encoding="utf-8")
        print(f"\n已写出 JSON: {out}")
    return 1 if res.get("overall") == "FAIL" else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as exc:  # pragma: no cover
        print(f"错误: {exc}", file=sys.stderr)
        sys.exit(2)
