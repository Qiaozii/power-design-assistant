#!/usr/bin/env python3
"""环路补偿综合、Bode 裕度与负载阶跃估计。

模式:
  voltage : 电压模式 buck + Type III（运放反相拓扑）K 因子综合
  current : 峰值电流模式 buck/boost/IBB + Type II（OTA 跨导）K 因子综合

示例:
  python loop_analysis.py --mode voltage --topology buck --vin 12 --vout 5 --iout 2 \
      --fsw 500 --l 10e-6 --cout 47e-6 --esr 10e-3 --vref 0.8 --rbot 10e3 --fc 50 --pm 60
  python loop_analysis.py --mode current --topology boost --vin 3.7 --vout 12 --iout 1 \
      --fsw 500 --l 22e-6 --cout 100e-6 --esr 5e-3 --vref 0.8 --gm-ps 2 --gm-ea 300e-6 --fc 2 --pm 60

仅依赖 Python 3 标准库。退出码: 0 = 无 FAIL；1 = FAIL 或数据校验错误；2 = 用法错误或异常。
"""
from __future__ import annotations

import argparse
import cmath
import json
import math
import sys
from pathlib import Path
from typing import Any, Callable

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

TAU = 2.0 * math.pi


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


def eng(x: float, unit: str = "") -> str:
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return "-"
    if x == 0:
        return f"0 {unit}".strip()
    prefixes = [(1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p"), (1e-15, "f")]
    ax = abs(x)
    for scale, p in prefixes:
        if ax >= scale:
            return f"{x/scale:.4g} {p}{unit}".strip()
    return f"{x:.3e} {unit}".strip()


def _finite(o: Any) -> Any:
    """把非有限浮点数（inf/nan）转为 None，保证输出是严格合法 JSON。"""
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: _finite(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_finite(v) for v in o]
    return o


def add_check(checks: list[dict], status: str, item: str, detail: str) -> None:
    checks.append({"status": status, "item": item, "detail": detail})


def log_grid(f0: float = 1.0, f1: float = 1e8, ppd: int = 80) -> list[float]:
    n = int(round(math.log10(f1 / f0) * ppd))
    return [f0 * 10 ** (i / ppd) for i in range(n + 1)]


def analyze_bode(fs: list[float], gains_db: list[float], phases: list[float]) -> dict:
    """从 dB 增益/相位（deg，已 unwrap）求穿越频率 fc、PM、GM。"""
    n = len(fs)
    fc = pm = float("nan")
    gm = float("inf")
    crossings = []
    for i in range(1, n):
        ga, gb = gains_db[i-1:i+1]
        a, b = phases[i-1:i+1]
        if (ga > 0 >= gb) or (ga < 0 <= gb):
            k = ga / (ga - gb)
            f = fs[i-1] * (fs[i] / fs[i-1]) ** k
            crossings.append((f, 180 + a + k * (b - a)))
        if (a > -180 >= b) or (a < -180 <= b):
            k = (-180 - a) / (b - a)
            gm = min(gm, -(ga + k * (gb - ga)))
    if crossings:
        fc, pm = min(crossings, key=lambda x: x[1])
    return {"fc": fc, "pm": pm, "gm": gm, "crossings": len(crossings),
            "fc_high": max((f for f, _ in crossings), default=fc)}


def bode_eval(T: Callable[[float], complex], f0: float = 1.0, f1: float = 1e8, ppd: int = 80) -> dict:
    fs = log_grid(f0, f1, ppd)
    gains: list[float] = []
    phases: list[float] = []
    prev = None
    for f in fs:
        v = T(f)
        mag = abs(v)
        gains.append(20.0 * math.log10(mag) if mag > 0 else -300.0)
        ph = math.degrees(cmath.phase(v))
        if prev is not None:
            while ph - prev > 180.0:
                ph -= 360.0
            while ph - prev < -180.0:
                ph += 360.0
        phases.append(ph)
        prev = ph
    out = analyze_bode(fs, gains, phases)
    out.update({"fs": fs, "gains_db": gains, "phases": phases})
    return out


def k_from_boost_type3(boost_deg: float) -> float:
    """Type III: boost = 4·atan(K) − 180°  =>  K = tan(45° + boost/4)."""
    return math.tan(math.radians(45.0 + boost_deg / 4.0))


def k_from_boost_type2(boost_deg: float) -> float:
    """Type II: boost = 2·atan(K) − 90°  =>  K = tan(45° + boost/2)."""
    return math.tan(math.radians(45.0 + boost_deg / 2.0))


def normalize_phase(x: float) -> float:
    while x > 180.0:
        x -= 360.0
    while x <= -180.0:
        x += 360.0
    return x


def cget(cfg: dict, key: str, default: Any) -> Any:
    """cfg 中键缺失或为 None 时返回 default（argparse 未传参时为 None）。"""
    v = cfg.get(key)
    return default if v is None else v


# --------------------------------------------------------------------------------------
# 电压模式 Buck + Type III
# --------------------------------------------------------------------------------------
def voltage_mode_buck(cfg: dict) -> dict:
    vin = float(cfg["vin"])
    vout = float(cfg["vout"])
    iout = float(cfg["iout"])
    fsw = float(cfg["fsw"]) * 1e3
    L = float(cfg["l"])
    C = float(cfg["cout"])
    esr = float(cget(cfg, "esr", 5e-3))
    vref = float(cget(cfg, "vref", 0.8))
    vramp = float(cget(cfg, "vramp", 1.0))
    rbot = float(cget(cfg, "rbot", 10e3))
    fc_target_khz = cfg.get("fc")
    pm_target = float(cget(cfg, "pm", 60.0))
    fc_target = float(fc_target_khz) * 1e3 if fc_target_khz else fsw / 10.0
    rtop = rbot * (vout / vref - 1.0)
    checks: list[dict] = []

    def H_ps(f: float, vin_: float = vin, iout_: float = iout) -> complex:
        s = 1j * TAU * f
        R = vout / iout_
        gvd = vin_ * (1 + s * esr * C) / (1 + s * (L / R + esr * C) + s * s * L * C * (1 + esr / R))
        # 运放反相输入，输出经 Zin 进入虚地。Ri 已是 Rtop，不能再乘一次分压比。
        return gvd / vramp

    # K 因子设计
    wc = TAU * fc_target
    Hc = H_ps(fc_target)
    mag_c = abs(Hc)
    phi_c = math.degrees(cmath.phase(Hc))
    phi_comp_des = normalize_phase(pm_target - 180.0 - phi_c)
    boost = phi_comp_des + 90.0
    boost_clamped = min(max(boost, 1.0), 150.0)
    clamp_note = None
    if abs(boost_clamped - boost) > 1e-9:
        clamp_note = f"所需相位提升 {boost:.1f}° 超出可实现范围 [1°,150°]，已钳位到 {boost_clamped:.1f}°"
    K = k_from_boost_type3(boost_clamped)
    fz = fc_target / K
    fp = fc_target * K

    # 元件综合
    Ri = rtop
    Rz = Ri * fz / (fp - fz)
    Cz = 1.0 / (TAU * Rz * fp)
    Rf0 = 10e3
    Cf0 = 1.0 / (TAU * Rf0 * fz)
    Cp0 = Cf0 / (fp / fz - 1.0)

    def gc_eval(f: float, Rf: float, Cf: float, Cp: float) -> complex:
        s = 1j * TAU * f
        Zf = 1.0 / (1.0 / (Rf + 1.0 / (s * Cf)) + s * Cp)
        Zin = 1.0 / (1.0 / Ri + 1.0 / (Rz + 1.0 / (s * Cz)))
        return Zf / Zin

    gc0_mag = abs(gc_eval(fc_target, Rf0, Cf0, Cp0))
    req_gc = 1.0 / mag_c
    Rf = Rf0 * req_gc / gc0_mag
    Cf = 1.0 / (TAU * Rf * fz)
    Cp = Cf / (fp / fz - 1.0)

    def T_nom(f: float, vin_: float = vin, iout_: float = iout) -> complex:
        return H_ps(f, vin_, iout_) * gc_eval(f, Rf, Cf, Cp)

    res_nom = bode_eval(T_nom)
    fc_actual, pm_actual, gm_actual = res_nom["fc"], res_nom["pm"], res_nom["gm"]

    # 角点
    vin_min = float(cget(cfg, "vin_min", vin))
    vin_max = float(cget(cfg, "vin_max", vin))
    load_min = float(cget(cfg, "load_min", 0.1 * iout))
    vin_pts = sorted(set([max(vin_min, 1e-6), vin, vin_max]))
    load_pts = sorted(set([max(load_min, 1e-6), max(load_min, 0.5 * iout), iout]))
    corners = []
    for v_ in vin_pts:
        for i_ in load_pts:
            if v_ <= vout:
                continue
            r = bode_eval(lambda f, v_=v_, i_=i_: T_nom(f, v_, i_))
            corners.append({"vin": v_, "iout": i_, "fc": r["fc"], "pm": r["pm"], "gm": r["gm"], "crossings": r["crossings"], "fc_high": r["fc_high"]})
    cors = [c for c in corners if math.isfinite(c["pm"]) and math.isfinite(c["fc"])]
    worst_pm = min((c["pm"] for c in cors), default=float("nan"))
    worst_gm = min((c["gm"] for c in corners if math.isfinite(c["gm"]) or c["gm"] == float("inf")), default=float("inf"))
    if len(cors) < len(corners):
        add_check(checks, "fail", "环路穿越", "有角点未找到 0 dB 交点，不能判断稳定，请复核扫频范围及模型。")
    if any(c["crossings"] > 1 for c in cors):
        add_check(checks, "warn", "多次穿越", "已取最小 PM 及最高交越频率，需进一步做 Nyquist 检查。")
    fc_max = max((c["fc_high"] for c in cors), default=float("nan"))
    fc_min = min((c["fc"] for c in cors), default=float("nan"))

    # 检查
    if worst_pm >= 45:
        add_check(checks, "ok", "相位裕度(最差角点)", f"PM_min = {worst_pm:.1f}° ≥ 45°")
    elif worst_pm >= 30:
        add_check(checks, "warn", "相位裕度(最差角点)", f"PM_min = {worst_pm:.1f}°（30–45°，偏低）")
    else:
        add_check(checks, "fail", "相位裕度(最差角点)", f"PM_min = {worst_pm:.1f}° < 30°")
    if worst_gm >= 10:
        add_check(checks, "ok", "增益裕度(最差角点)", f"GM_min = {worst_gm:.1f} dB ≥ 10 dB" if math.isfinite(worst_gm) else "扫频范围内未见 −180° 交点，GM 无数值下界")
    elif worst_gm >= 6:
        add_check(checks, "warn", "增益裕度(最差角点)", f"GM_min = {worst_gm:.1f} dB（6–10 dB）")
    else:
        add_check(checks, "fail", "增益裕度(最差角点)", f"GM_min = {worst_gm:.1f} dB < 6 dB")
    if not math.isfinite(fc_max):
        add_check(checks, "fail", "穿越频率", "无有效角点")
    elif fc_max > fsw / 5:
        add_check(checks, "warn" if fc_max <= fsw / 3 else "fail", "穿越频率", f"fc_max = {eng(fc_max, 'Hz')} > fsw/5 = {eng(fsw/5, 'Hz')}")
    else:
        add_check(checks, "ok", "穿越频率", f"fc_max = {eng(fc_max, 'Hz')} ≤ fsw/5 = {eng(fsw/5, 'Hz')}")
    if clamp_note:
        add_check(checks, "warn", "相位提升", clamp_note)

    # 动态估计
    f0_lc = 1.0 / (TAU * math.sqrt(L * C))
    f_esr = 1.0 / (TAU * esr * C) if esr > 0 else float("inf")
    Q = (vout / iout) * math.sqrt(C / L)
    dyn = dynamic_checks(cfg, checks, T_nom, vout, iout, L, C, esr, fsw, fc_actual, topology="buck", vin=vin)

    design = {
        "tool": "loop_analysis",
        "schema_version": "1.0",
        "mode": "voltage",
        "topology": "buck",
        "fc_target_hz": fc_target,
        "pm_target_deg": pm_target,
        "f0_lc_hz": f0_lc,
        "f_esr_hz": f_esr,
        "Q": Q,
        "gain_at_fc_db": 20 * math.log10(mag_c),
        "plant_phase_at_fc_deg": phi_c,
        "phase_boost_deg": boost_clamped,
        "K": K,
        "fz_hz": fz,
        "fp_hz": fp,
        "components": {
            "Ri_ohm": Ri,
            "Rz_ohm": Rz,
            "Cz_f": Cz,
            "Rf_ohm": Rf,
            "Cf_f": Cf,
            "Cp_f": Cp,
        },
        "nominal": {"fc": fc_actual, "pm": pm_actual, "gm": gm_actual},
        "corners": corners,
        "worst": {"pm": worst_pm, "gm": worst_gm, "fc_min": fc_min, "fc_max": fc_max},
        "dynamic": dyn,
        "checks": checks,
    }
    return design


# --------------------------------------------------------------------------------------
# 峰值电流模式 + Type II (OTA)
# --------------------------------------------------------------------------------------
def current_mode(cfg: dict) -> dict:
    topo = cfg.get("topology", "buck")
    vin = float(cfg["vin"])
    vout = float(cfg["vout"])
    iout = float(cfg["iout"])
    fsw = float(cfg["fsw"]) * 1e3
    L = float(cfg["l"])
    C = float(cfg["cout"])
    esr = float(cget(cfg, "esr", 5e-3))
    vref = float(cget(cfg, "vref", 0.8))
    gm_ps = cfg.get("gm_ps")
    if gm_ps is None:
        raise SystemExit("current 模式需要 --gm-ps（电流检测+调制器等效跨导 A/V，来自 datasheet/设计工具）")
    gm_ps = float(gm_ps)
    gm_ea = float(cget(cfg, "gm_ea", 300e-6))
    fc_target_khz = cfg.get("fc")
    pm_target = float(cget(cfg, "pm", 60.0))
    fc_target = float(fc_target_khz) * 1e3 if fc_target_khz else fsw / 10.0
    kfb = vref / vout
    checks: list[dict] = []

    def duty(vin_: float) -> float:
        if topo == "buck":
            return min(vout / vin_, 0.999)
        if topo == "boost":
            return min(max(1.0 - vin_ / vout, 0.0), 0.999)
        if topo == "ibb":
            return min(vout / (vin_ + vout), 0.999)
        raise SystemExit(f"未知 topology: {topo}")

    def params(vin_: float, iout_: float) -> dict:
        d = duty(vin_)
        R = vout / iout_
        if topo == "buck":
            k = gm_ps * R
            fp = 1.0 / (TAU * R * C)
            frhp = float("inf")
        elif topo == "boost":
            k = gm_ps * R * (1 - d) / 2.0
            fp = 2.0 / (TAU * R * C)
            frhp = R * (1 - d) ** 2 / (TAU * L)
        else:
            k = gm_ps * R * (1 - d) / (1 + d)
            fp = (1 + d) / (TAU * R * C)
            frhp = R * (1 - d) ** 2 / (TAU * d * L)
        return {"D": d, "R": R, "k": k, "fp": fp, "frhp": frhp, "fesr": (1.0 / (TAU * esr * C)) if esr > 0 else float("inf")}

    def H_ps(f: float, vin_: float = vin, iout_: float = iout) -> complex:
        p = params(vin_, iout_)
        s = 1j * TAU * f
        g = kfb * p["k"] / (1 + s / (TAU * p["fp"]))
        if math.isfinite(p["fesr"]):
            g *= (1 + s / (TAU * p["fesr"]))
        if math.isfinite(p["frhp"]):
            g *= (1 - s / (TAU * p["frhp"]))
        return g

    # K 因子（Type II）
    Hc = H_ps(fc_target)
    mag_c = abs(Hc)
    phi_c = math.degrees(cmath.phase(Hc))
    phi_comp_des = normalize_phase(pm_target - 180.0 - phi_c)
    boost = phi_comp_des + 90.0
    clamp_note = None
    boost_c = min(max(boost, 2.0), 88.0)
    if abs(boost_c - boost) > 1e-9:
        clamp_note = f"所需相位提升 {boost:.1f}° 超出 Type II 范围 [2°,88°]，已钳位到 {boost_c:.1f}°"
    K = k_from_boost_type2(boost_c)
    if K < 1.02:
        K = 1.02
    fz = fc_target / K
    fp = fc_target * K

    # OTA Type II: Zc = (Rc + 1/(sCc)) || (1/(sCp))
    Cc0 = 1e-9
    Rc0 = 1.0 / (TAU * fz * Cc0)
    Cp0 = Cc0 / (K * K - 1.0)

    def zc_eval(f: float, Rc: float, Cc: float, Cp: float) -> complex:
        s = 1j * TAU * f
        return 1.0 / (1.0 / (Rc + 1.0 / (s * Cc)) + s * Cp)

    zc0_mag = abs(zc_eval(fc_target, Rc0, Cc0, Cp0))
    req_zc = (1.0 / mag_c) / gm_ea  # |Zc(fc)| 需求
    Cc = Cc0 * (zc0_mag / req_zc)  # Zc ∝ 1/Cc
    Rc = 1.0 / (TAU * fz * Cc)
    Cp = Cc / (K * K - 1.0)

    def T_nom(f: float, vin_: float = vin, iout_: float = iout) -> complex:
        return H_ps(f, vin_, iout_) * gm_ea * zc_eval(f, Rc, Cc, Cp)

    res_nom = bode_eval(T_nom)
    fc_actual, pm_actual, gm_actual = res_nom["fc"], res_nom["pm"], res_nom["gm"]
    p_nom = params(vin, iout)

    vin_min = float(cget(cfg, "vin_min", vin))
    vin_max = float(cget(cfg, "vin_max", vin))
    load_min = float(cget(cfg, "load_min", 0.1 * iout))
    vin_pts = sorted(set([max(vin_min, 1e-6), vin, vin_max]))
    load_pts = sorted(set([max(load_min, 1e-6), max(load_min, 0.5 * iout), iout]))
    corners = []
    for v_ in vin_pts:
        for i_ in load_pts:
            if (topo == "buck" and v_ <= vout) or (topo == "boost" and v_ >= vout):
                continue
            r = bode_eval(lambda f, v_=v_, i_=i_: T_nom(f, v_, i_))
            corners.append({"vin": v_, "iout": i_, "fc": r["fc"], "pm": r["pm"], "gm": r["gm"], "crossings": r["crossings"], "fc_high": r["fc_high"], "frhp": params(v_, i_)["frhp"]})
    cors = [c for c in corners if math.isfinite(c["pm"]) and math.isfinite(c["fc"])]
    worst_pm = min((c["pm"] for c in cors), default=float("nan"))
    finite_gms = [c["gm"] for c in corners if math.isfinite(c["gm"])]
    worst_gm = min(finite_gms) if finite_gms else float("inf")
    if len(cors) < len(corners):
        add_check(checks, "fail", "环路穿越", "有角点未找到 0 dB 交点，不能判断稳定，请复核扫频范围及模型。")
    if any(c["crossings"] > 1 for c in cors):
        add_check(checks, "warn", "多次穿越", "已取最小 PM 及最高交越频率，需进一步做 Nyquist 检查。")
    fc_max = max((c["fc_high"] for c in cors), default=float("nan"))
    fc_min = min((c["fc"] for c in cors), default=float("nan"))

    if worst_pm >= 45:
        add_check(checks, "ok", "相位裕度(最差角点)", f"PM_min = {worst_pm:.1f}° ≥ 45°")
    elif worst_pm >= 30:
        add_check(checks, "warn", "相位裕度(最差角点)", f"PM_min = {worst_pm:.1f}°（30–45°，偏低）")
    else:
        add_check(checks, "fail", "相位裕度(最差角点)", f"PM_min = {worst_pm:.1f}° < 30°")
    if worst_gm >= 10:
        add_check(checks, "ok", "增益裕度(最差角点)", f"GM_min = {worst_gm:.1f} dB ≥ 10 dB" if math.isfinite(worst_gm) else "扫频范围内未见 −180° 交点，GM 无数值下界")
    elif worst_gm >= 6:
        add_check(checks, "warn", "增益裕度(最差角点)", f"GM_min = {worst_gm:.1f} dB（6–10 dB）")
    else:
        add_check(checks, "fail", "增益裕度(最差角点)", f"GM_min = {worst_gm:.1f} dB < 6 dB")
    if not math.isfinite(fc_max):
        add_check(checks, "fail", "穿越频率", "无有效角点")
    elif fc_max > fsw / 5:
        add_check(checks, "warn" if fc_max <= fsw / 3 else "fail", "穿越频率", f"fc_max = {eng(fc_max, 'Hz')} > fsw/5 = {eng(fsw/5, 'Hz')}")
    else:
        add_check(checks, "ok", "穿越频率", f"fc_max = {eng(fc_max, 'Hz')} ≤ fsw/5")
    if math.isfinite(p_nom["frhp"]) and cors:
        crit = max(cors, key=lambda c: c["fc_high"] / c["frhp"])
        ratio = crit["fc_high"] / crit["frhp"]
        if ratio <= 1 / 3:
            add_check(checks, "ok", "RHP 零点约束", f"f_RHP = {eng(crit['frhp'], 'Hz')}，fc/f_RHP = {ratio:.2f} ≤ 1/3")
        elif ratio <= 0.5:
            add_check(checks, "warn", "RHP 零点约束", f"fc/f_RHP = {ratio:.2f}（0.33–0.5，偏高）")
        else:
            add_check(checks, "fail", "RHP 零点约束", f"fc/f_RHP = {ratio:.2f} > 0.5，RHP 零点严重侵蚀相位")
        checks[-1]["detail"] += f"（最差 Vin={crit['vin']:g} V，Iout={crit['iout']:g} A）"
    elif topo == "buck":
        add_check(checks, "ok", "RHP 零点约束", "buck 无 RHP 零点")
    duty_max = max(duty(v) for v in vin_pts)
    if duty_max > 0.5:
        add_check(checks, "warn", "斜坡补偿", f"最大 D = {duty_max:.2f} > 0.5：确认斜坡补偿足够（次谐波振荡风险）")
    if clamp_note:
        add_check(checks, "warn", "相位提升", clamp_note)

    dyn = dynamic_checks(cfg, checks, T_nom, vout, iout, L, C, esr, fsw, fc_actual, topology=topo, vin=vin)

    design = {
        "tool": "loop_analysis",
        "schema_version": "1.0",
        "mode": "current",
        "topology": topo,
        "fc_target_hz": fc_target,
        "pm_target_deg": pm_target,
        "D": p_nom["D"],
        "Rload": p_nom["R"],
        "fp_hz": p_nom["fp"],
        "fesr_hz": p_nom["fesr"],
        "frhp_hz": p_nom["frhp"],
        "gain_at_fc_db": 20 * math.log10(mag_c),
        "plant_phase_at_fc_deg": phi_c,
        "phase_boost_deg": boost_c,
        "K": K,
        "fz_hz": fz,
        "fp_comp_hz": fp,
        "components": {
            "gm_ea_s": gm_ea,
            "Rc_ohm": Rc,
            "Cc_f": Cc,
            "Cp_f": Cp,
        },
        "nominal": {"fc": fc_actual, "pm": pm_actual, "gm": gm_actual},
        "corners": corners,
        "worst": {"pm": worst_pm, "gm": worst_gm, "fc_min": fc_min, "fc_max": fc_max},
        "dynamic": dyn,
        "checks": checks,
    }
    if topo == "buck":
        design["f0_lc_hz"] = 1.0 / (TAU * math.sqrt(L * C))
        design["Q"] = (vout / iout) * math.sqrt(C / L)
    return design


# --------------------------------------------------------------------------------------
# 动态响应估计（闭环输出阻抗 + 经典近似）
# --------------------------------------------------------------------------------------
def dynamic_checks(cfg: dict, checks: list[dict], T_func: Callable[[float], complex], vout: float, iout: float,
                   L: float, C: float, esr: float, fsw: float, fc: float, topology: str, vin: float) -> dict:
    step_a = cfg.get("step_a")
    if not step_a:
        return {}
    step_a = float(step_a)
    if topology != "buck":
        add_check(checks, "warn", "瞬态模型", "Boost/IBB 的阶跃仅作量级参考，需考虑 RHP 零点及开关供能窗口。")
    # 闭环输出阻抗
    fs = log_grid(10.0, 1e8, 40)
    zmax = 0.0
    fzmax = 0.0
    R = vout / iout
    for f in fs:
        s = 1j * TAU * f
        zc = esr + 1.0 / (s * C)
        if topology == "buck" and cfg.get("mode") == "voltage":
            yo = 1.0 / R + 1.0 / zc + 1.0 / (s * L)
        else:
            yo = 1.0 / R + 1.0 / zc
        zo = 1.0 / yo
        t = T_func(f)
        zcl = abs(zo / (1.0 + t))
        if zcl > zmax:
            zmax, fzmax = zcl, f
    # 经典近似
    fc_eff = fc if math.isfinite(fc) else fsw / 10.0
    vin_slew = float(cget(cfg, "vin_min", vin))
    if topology == "buck":
        slope = max(vin_slew - vout, 1e-6) / L
    else:
        slope = vin / L
    t_slew = step_a / slope
    dv_esr = step_a * esr
    dv_charge = step_a / (TAU * fc_eff * C) if C > 0 else float("inf")
    dv_slew = (0.5 * step_a * t_slew) / C if C > 0 else float("inf")
    droop = dv_esr + max(dv_charge, dv_slew)
    detail = (
        f"ΔV ≈ ESR {dv_esr*1e3:.1f} + max(电荷 {dv_charge*1e3:.1f}, 斜率 {dv_slew*1e3:.1f}) = {droop*1e3:.1f} mV "
        f"(ΔI={step_a:g} A, fc={fc_eff/1e3:.1f} kHz, C={C*1e6:g} µF)；max|Z_cl| = {zmax*1e3:.1f} mΩ @ {eng(fzmax, 'Hz')}"
    )
    dv_budget_mv = cfg.get("dv_tran_mv")
    if dv_budget_mv is not None:
        b = float(dv_budget_mv) * 1e-3
        if droop > b:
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
    return {"droop_v": droop, "z_cl_max_ohm": zmax, "f_zmax_hz": fzmax, "esr_drop_v": dv_esr,
            "charge_drop_v": dv_charge, "slew_drop_v": dv_slew}


def render(d: dict) -> str:
    out: list[str] = []
    out.append("=" * 78)
    out.append(f"环路补偿与稳定性分析  |  mode={d['mode']}  topology={d['topology']}")
    out.append("=" * 78)
    out.append(f"\n[1] 设计目标: fc_target = {eng(d['fc_target_hz'], 'Hz')}, PM_target = {d['pm_target_deg']:g}°")
    rows = []
    if d["mode"] == "voltage":
        rows += [
            ["LC 谐振 f0", "1/(2π√(LC))", eng(d["f0_lc_hz"], "Hz")],
            ["ESR 零点 f_esr", "1/(2π·ESR·C)", eng(d["f_esr_hz"], "Hz") if math.isfinite(d["f_esr_hz"]) else "∞"],
            ["品质因数 Q（满载近似）", "R·√(C/L)", f"{d['Q']:.3g}"],
        ]
    else:
        rows += [
            ["占空比 D", "-", f"{d['D']:.3f}"],
            ["主极点 fp", "-", eng(d["fp_hz"], "Hz")],
            ["ESR 零点", "-", eng(d["fesr_hz"], "Hz") if math.isfinite(d["fesr_hz"]) else "∞"],
            ["RHP 零点", "-", eng(d["frhp_hz"], "Hz") if math.isfinite(d["frhp_hz"]) else "无"],
        ]
    rows += [
        ["功率级在 fc 的增益", "|H_ps(jωc)|", f"{d['gain_at_fc_db']:.2f} dB"],
        ["功率级在 fc 的相位", "∠H_ps(jωc)", f"{d['plant_phase_at_fc_deg']:.1f}°"],
        ["所需相位提升", "PM_target − 180° − φ_ps + 90°", f"{d['phase_boost_deg']:.1f}°"],
        ["K 因子", "tan(45° + boost/4) [Type III] / tan(45° + boost/2) [Type II]", f"{d['K']:.3f}"],
        ["零点频率 fz", "fc/K", eng(d["fz_hz"], "Hz")],
        ["极点频率 fp", "fc·K", eng(d.get("fp_comp_hz", d.get("fp_hz")), "Hz")],
    ]
    out.append(table(["项目", "公式/说明", "值"], rows))

    out.append("\n[2] 补偿网络元件值（E24/E96 标准值需另取）")
    c = d["components"]
    if d["mode"] == "voltage":
        c_rows = [
            ["输入电阻 Ri = Rtop", "分压上电阻", eng(c["Ri_ohm"], "Ω")],
            ["输入网络 Rz", "Ri·fz/(fp−fz)", eng(c["Rz_ohm"], "Ω")],
            ["输入网络 Cz", "1/(2π·Rz·fp)", eng(c["Cz_f"], "F")],
            ["反馈电阻 Rf", "增益缩放", eng(c["Rf_ohm"], "Ω")],
            ["反馈电容 Cf", "1/(2π·Rf·fz)", eng(c["Cf_f"], "F")],
            ["反馈电容 Cp", "Cf/(K²−1)", eng(c["Cp_f"], "F")],
        ]
    else:
        c_rows = [
            ["跨导 gm_ea", "OTA 输入", eng(c["gm_ea_s"], "S")],
            ["补偿电阻 Rc", "1/(2π·fz·Cc)", eng(c["Rc_ohm"], "Ω")],
            ["补偿电容 Cc", "积分/零点", eng(c["Cc_f"], "F")],
            ["补偿电容 Cp", "Cc/(K²−1)", eng(c["Cp_f"], "F")],
        ]
    out.append(table(["元件", "公式/说明", "值"], c_rows))

    out.append("\n[3] Bode 复核（标称点）与角点最差裕度")
    nom = d["nominal"]
    nom_rows = [
        ["穿越频率 fc", eng(nom["fc"], "Hz")],
        ["相位裕度 PM", f"{nom['pm']:.1f}°" if math.isfinite(nom["pm"]) else "-"],
        ["增益裕度 GM", f"{nom['gm']:.1f} dB" if math.isfinite(nom["gm"]) else "未测得"],
    ]
    out.append(table(["指标（标称）", "值"], nom_rows))
    rows = []
    for cr in d["corners"]:
        rows.append(
            [
                f"{cr['vin']:g}",
                f"{cr['iout']:g}",
                eng(cr["fc"], "Hz") if math.isfinite(cr["fc"]) else "-",
                f"{cr['pm']:.1f}°" if math.isfinite(cr["pm"]) else "-",
                f"{cr['gm']:.1f} dB" if math.isfinite(cr["gm"]) else "未测得",
            ]
        )
    out.append(table(["Vin(V)", "Iout(A)", "fc", "PM", "GM"], rows))
    w = d["worst"]
    out.append(
        f"最差角点: PM_min = {w['pm']:.1f}°, GM_min = {format(w['gm'], '.1f') + ' dB' if math.isfinite(w['gm']) else '未测得'}, fc 范围 = {eng(w['fc_min'],'Hz')} ~ {eng(w['fc_max'],'Hz')}"
    )

    if d.get("dynamic"):
        dy = d["dynamic"]
        out.append("\n[4] 动态响应估计")
        d_rows = [
            ["ESR 跳变", f"{dy['esr_drop_v']*1e3:.1f} mV"],
            ["电荷/斜率项", f"{max(dy['charge_drop_v'], dy['slew_drop_v'])*1e3:.1f} mV"],
            ["Droop 合计（一阶近似）", f"{dy['droop_v']*1e3:.1f} mV"],
            ["闭环输出阻抗峰值 max|Z_cl|", f"{dy['z_cl_max_ohm']*1e3:.1f} mΩ @ {eng(dy['f_zmax_hz'],'Hz')}"],
        ]
        out.append(table(["项目", "值"], d_rows))

    out.append("\n[5] 设计检查")
    rows = [[c_["status"].upper(), c_["item"], c_["detail"]] for c_ in d["checks"]]
    out.append(table(["状态", "检查项", "说明"], rows))
    overall = "FAIL" if any(c_["status"] == "fail" for c_ in d["checks"]) else ("WARN" if any(c_["status"] == "warn" for c_ in d["checks"]) else "PASS")
    d["overall"] = overall
    out.append("\n" + "=" * 78)
    out.append(f"总体结论: {overall}   (小信号解析模型；请用 SPICE/FRA 仿真与实板复核)")
    out.append("=" * 78)
    return "\n".join(out)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="环路补偿综合与稳定性分析（Type III 电压模式 / Type II 电流模式）")
    ap.add_argument("--mode", choices=["voltage", "current"], default="voltage")
    ap.add_argument("--topology", choices=["buck", "boost", "ibb"], default="buck")
    ap.add_argument("--vin", type=float, required=True, help="标称输入电压 V")
    ap.add_argument("--vin-min", dest="vin_min", type=float)
    ap.add_argument("--vin-max", dest="vin_max", type=float)
    ap.add_argument("--vout", type=float, required=True, help="输出电压 V")
    ap.add_argument("--iout", type=float, required=True, help="额定输出电流 A")
    ap.add_argument("--load-min", dest="load_min", type=float, help="最小负载电流 A（角点扫描，默认 0.1×Iout）")
    ap.add_argument("--fsw", type=float, required=True, help="开关频率 kHz")
    ap.add_argument("--l", type=float, required=True, help="电感 H")
    ap.add_argument("--cout", type=float, required=True, help="输出电容 F（有效值）")
    ap.add_argument("--esr", type=float, help="输出电容 ESR Ω（默认 5e-3）")
    ap.add_argument("--vref", type=float, help="反馈基准 V（默认 0.8）")
    ap.add_argument("--vramp", type=float, help="PWM 锯齿幅值 V（电压模式，默认 1.0）")
    ap.add_argument("--rbot", type=float, help="反馈下电阻 Ω（默认 10000）")
    ap.add_argument("--fc", type=float, help="目标穿越频率 kHz（默认 fsw/10）")
    ap.add_argument("--pm", type=float, default=60.0, help="目标相位裕度 °（默认 60）")
    ap.add_argument("--gm-ps", dest="gm_ps", type=float, help="电流模式功率级等效跨导 A/V（current 模式必填）")
    ap.add_argument("--gm-ea", dest="gm_ea", type=float, default=300e-6, help="OTA 跨导 S（current 模式，默认 300e-6）")
    ap.add_argument("--step-a", dest="step_a", type=float, help="负载阶跃 ΔI（A）用于 Droop 估计")
    ap.add_argument("--dv-tran-mv", dest="dv_tran_mv", type=float, help="瞬态电压预算 mV")
    ap.add_argument("--json", dest="json_out", help="输出 JSON 结果文件")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    cfg = vars(args)
    cfg["mode"] = args.mode
    for k in ("vin", "vout", "iout", "fsw", "l", "cout"):
        if cfg.get(k) is None or float(cfg[k]) <= 0:
            ap.error(f"--{k} 必须为正数")
    for k, value in cfg.items():
        if isinstance(value, float) and (not math.isfinite(value) or value < 0 or (value == 0 and k != "esr")):
            ap.error(f"无效数值 {k}")
    lo, hi = cget(cfg, "vin_min", args.vin), cget(cfg, "vin_max", args.vin)
    if not lo <= args.vin <= hi or cget(cfg, "load_min", args.iout) > args.iout:
        ap.error("需满足 vin_min ≤ vin ≤ vin_max 且 load_min ≤ iout")
    if cget(cfg, "vref", 0.8) >= args.vout:
        ap.error("反馈模型要求 vref < vout，请指定真实基准")
    if args.dv_tran_mv is not None and args.step_a is None:
        ap.error("瞬态预算需要 --step-a")
    if args.topology == "buck" and lo <= args.vout:
        ap.error("buck 拓扑需要 vin > vout")
    if args.topology == "boost" and hi >= args.vout:
        ap.error("boost 拓扑需要 vin < vout")
    if args.mode == "voltage":
        if args.topology != "buck":
            ap.error("voltage 模式当前仅支持 topology=buck；boost/ibb 请用 --mode current")
        res = voltage_mode_buck(cfg)
    else:
        res = current_mode(cfg)
    print(render(res))
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(_finite(res), ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
        print(f"\n已写出 JSON: {out}")
    return 1 if res["overall"] == "FAIL" else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as exc:  # pragma: no cover
        print(f"错误: {exc}", file=sys.stderr)
        sys.exit(2)
