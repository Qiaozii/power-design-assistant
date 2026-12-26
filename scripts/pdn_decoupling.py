#!/usr/bin/env python3
"""PDN 去耦网络阻抗分析、反谐振检查、负载阶跃 Droop（FFT）与去耦增补建议。

用法:
    python pdn_decoupling.py assets/pdn_example.json
    python pdn_decoupling.py assets/pdn_example.json --suggest
    python pdn_decoupling.py assets/pdn_example.json --json out/pdn.json

仅依赖 Python 3 标准库。退出码: 0 = 无 FAIL；1 = FAIL 或数据校验错误；2 = 用法错误或异常。
"""
from __future__ import annotations

import argparse
import cmath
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
    prefixes = [(1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p")]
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


# ---------- 电容组 / PDN 模型 ----------
def prep_caps(caps: list[dict]) -> list[dict]:
    out = []
    for c in caps:
        derate = float(c.get("derate_pct", 0.0)) / 100.0
        c_eff = float(c.get("c_uf", 0.0)) * 1e-6 * (1 - derate)
        esr = float(c.get("esr_mohm", 0.0)) * 1e-3
        esl = float(c.get("esl_nh", 0.0))
        mount = float(c.get("mount_nh", 0.0))
        l_eff = (esl + mount) * 1e-9
        count = c.get("count", 1)
        if (type(count) is not int or count < 1 or not 0 <= derate < 1 or c_eff <= 0
                or not all(math.isfinite(x) and x >= 0 for x in (c_eff, esr, esl, mount))):
            raise SystemExit(f"无效电容 {c.get('name', 'cap')}，检查数量、容值、ESR/ESL、安装电感和降额 [0,100)%")
        out.append(
            {
                "name": c.get("name", "cap"),
                "c_nom_uf": float(c.get("c_uf", 0.0)),
                "c_eff_f": c_eff,
                "esr_ohm": esr,
                "l_h": l_eff,
                "derate_pct": float(c.get("derate_pct", 0.0)),
                "count": count,
                "srf_hz": 1.0 / (TAU * math.sqrt(l_eff * c_eff)) if l_eff > 0 else float("inf"),
            }
        )
    return out


def z_group(f: float, cap: dict) -> complex:
    w = TAU * f
    z = complex(cap["esr_ohm"], w * cap["l_h"]) + 1.0 / complex(0.0, w * cap["c_eff_f"])
    return z / cap["count"]


def z_vrm_branch(f: float, r_vrm: float, l_vrm: float, bw_hz: float | None) -> complex:
    """VRM 输出阻抗近似：R_vrm + 感性项。给定带宽 bw 时，低于带宽的感性项按 f/(f+bw) 衰减（环路抑制）。"""
    x = TAU * f * l_vrm
    if bw_hz and bw_hz > 0:
        x *= f / (f + bw_hz)
    return complex(r_vrm, x)


def z_pdn(f: float, caps: list[dict], r_vrm: float, l_vrm: float, bw_hz: float | None = None) -> complex:
    zv = z_vrm_branch(f, r_vrm, l_vrm, bw_hz)
    y = 1.0 / zv if abs(zv) > 0 else 1e9
    for c in caps:
        zg = z_group(f, c)
        if not zg:
            return 0j
        y += 1.0 / zg
    return 1.0 / y


def log_grid(f0: float, f1: float, ppd: int) -> list[float]:
    n = int(round(math.log10(f1 / f0) * ppd))
    return [f0 * 10 ** (i / ppd) for i in range(n + 1)]


def sweep_metrics(caps: list[dict], r_vrm: float, l_vrm: float, f0: float, f1: float, ppd: int,
                  band: tuple[float, float], bw_hz: float | None = None) -> dict:
    fs = sorted({f for f in log_grid(f0, f1, ppd) if f <= f1} | {f0, f1, *band})
    zmag = [abs(z_pdn(f, caps, r_vrm, l_vrm, bw_hz)) for f in fs]
    b0, b1 = band
    in_band = [(f, z) for f, z in zip(fs, zmag) if b0 <= f <= b1]
    if not f0 <= b0 < b1 <= f1:
        raise SystemExit("eval_band_hz 必须在扫频范围内且递增")
    fmax, zmax = max(in_band, key=lambda tz: tz[1])
    # 局部峰值
    peaks = []
    for i in range(1, len(fs) - 1):
        if b0 <= fs[i] <= b1 and zmag[i] > zmag[i - 1] and zmag[i] >= zmag[i + 1]:
            peaks.append((fs[i], zmag[i]))
    peaks.sort(key=lambda p: -p[1])
    return {"fs": fs, "zmag": zmag, "f_max": fmax, "z_max": zmax, "peaks": peaks[:8]}


# ---------- 纯 Python FFT ----------
def fft(a: list[complex], invert: bool = False) -> None:
    n = len(a)
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            a[i], a[j] = a[j], a[i]
    length = 2
    sign = 1.0 if invert else -1.0
    while length <= n:
        ang = sign * TAU / length
        wlen = complex(math.cos(ang), math.sin(ang))
        half = length // 2
        for i in range(0, n, length):
            w = 1.0 + 0.0j
            for k in range(i, i + half):
                u = a[k]
                v = a[k + half] * w
                a[k] = u + v
                a[k + half] = u - v
                w *= wlen
        length <<= 1
    if invert:
        inv_n = 1.0 / n
        for i in range(n):
            a[i] *= inv_n


def step_response(caps: list[dict], r_vrm: float, l_vrm: float, i_step: float,
                  span_us: float = 100.0, n: int = 32768, bw_hz: float | None = None,
                  rise_ns: float = 0.0) -> dict:
    """周期性梯形负载的频域卷积。正的 Z·ΔI 表示负载上升时电源轨跌落。"""
    n = 1 << max(8, int(math.ceil(math.log2(max(n, 256)))))
    span = float(span_us) * 1e-6
    df = 1.0 / span
    dt = span / n
    half = n // 2
    rise = rise_ns * 1e-9
    if not 0 <= rise < span / 4:
        raise SystemExit("step_rise_ns 必须小于四分之一个 FFT 周期")
    # 一半周期加载、一半卸载，避免把末端卸载当成上升沿的响应。
    ramp = [complex(min(1, k * dt / rise) if rise else 1) for k in range(half)]
    spec = ramp + [1 - x for x in ramp]
    fft(spec)
    spec[0] *= r_vrm
    for k in range(1, half):
        spec[k] *= z_pdn(k * df, caps, r_vrm, l_vrm, bw_hz)
        spec[n - k] = spec[k].conjugate()
    spec[half] *= z_pdn(half * df, caps, r_vrm, l_vrm, bw_hz).real
    fft(spec, invert=True)
    # 仅取加载后首个四分之一周期，留出换向前的保护时窗，避免截带泄漏。
    window = n // 4
    s = [v.real for v in spec[:window]]
    final = r_vrm
    i_peak = max(range(window), key=s.__getitem__)
    droop_ohm = max(0.0, s[i_peak])
    v_peak_droop = i_step * droop_ohm * 1e3
    v_overshoot = i_step * max(0.0, -min(v.real for v in spec[half:half + window])) * 1e3
    v_final = i_step * final * 1e3
    t_peak_us = i_peak * dt * 1e6
    # 建立时间：最后一次偏离终值超过峰值 5%
    tol = max(0.05 * droop_ohm, 1e-9)
    settle_idx = 0
    for k in range(window - 1, -1, -1):
        if abs(s[k] - final) > tol:
            settle_idx = k
            break
    exceeds = settle_idx > 0.95 * window
    t_settle_us = None if exceeds else settle_idx * dt * 1e6
    # 振铃频率：过终值交点的平均频率（取峰后）
    crossings = []
    for k in range(i_peak + 1, window - 1):
        a = s[k] - final
        b = s[k + 1] - final
        if a == 0 or (a < 0) != (b < 0):
            crossings.append(k * dt)
            if len(crossings) >= 20:
                break
    f_ring = None
    if len(crossings) >= 2 and (crossings[-1] - crossings[0]) > 0:
        f_ring = (len(crossings) - 1) / (2.0 * (crossings[-1] - crossings[0]))
    return {
        "v_peak_droop_mv": v_peak_droop,
        "v_overshoot_mv": v_overshoot,
        "v_final_mv": v_final,
        "t_peak_us": t_peak_us,
        "t_settle_us": t_settle_us,
        "settle_exceeds_window": exceeds,
        "f_ring_hz": f_ring,
        "step_rise_ns": rise_ns,
        "n": n,
        "dt": dt,
        "df": df,
    }


def analyze(cfg: dict, do_suggest: bool = False) -> dict:
    rail = cfg.get("rail", "rail")
    v_nom = float(cfg.get("v_nom", 0.0))
    i_step = float(cfg.get("i_step", 0.0))
    if not math.isfinite(i_step) or i_step <= 0:
        raise SystemExit("i_step 必须 > 0")
    tran_budget_mv = float(cfg.get("transient_budget_mv", 0.0))
    if not math.isfinite(tran_budget_mv) or tran_budget_mv <= 0:
        raise SystemExit("transient_budget_mv 必须 > 0")
    ripple_budget_mv = cfg.get("ripple_budget_mv")
    z_target = (tran_budget_mv * 1e-3) / i_step
    vrm = cfg.get("vrm", {}) or {}
    r_vrm = float(vrm.get("r_mohm", 1.0)) * 1e-3
    l_vrm = float(vrm.get("l_nh", 50.0)) * 1e-9
    bw_hz = float(vrm["bw_khz"]) * 1e3 if vrm.get("bw_khz") else None
    caps = prep_caps(cfg.get("capacitors", []) or [])
    if not caps:
        raise SystemExit("capacitors 不能为空")
    cands_raw = cfg.get("candidates", []) or []
    sweep = cfg.get("sweep", {}) or {}
    f0 = float(sweep.get("f_min_hz", 1e3))
    f1 = float(sweep.get("f_max_hz", 1e9))
    ppd = int(sweep.get("points_per_decade", 40))
    band = cfg.get("eval_band_hz", [f0, min(f1, 1e8)])
    band = (float(band[0]), float(band[1]))
    sr_cfg = cfg.get("step_response", {}) or {}
    span_us = float(sr_cfg.get("span_us", 100.0))
    fft_points = int(sr_cfg.get("fft_points", 32768))

    rise_ns = float(cfg.get("step_rise_ns", sr_cfg.get("rise_ns", 0)))
    if (not all(math.isfinite(x) and x >= 0 for x in (r_vrm, l_vrm, bw_hz or 0, span_us, f1))
            or not (0 < f0 < f1 and span_us > 0 and ppd > 0 and fft_points > 0)):
        raise SystemExit("检查 VRM 参数、扫频范围和 FFT 时窗")
    checks: list[dict] = []
    i_load_max = cfg.get("i_load_max")
    if i_load_max is not None and i_step > float(i_load_max):
        add_check(checks, "warn", "负载阶跃参数", f"ΔI_step {i_step:g} A > i_load_max {float(i_load_max):g} A，请确认负载谱合理性")
    base = sweep_metrics(caps, r_vrm, l_vrm, f0, f1, ppd, band, bw_hz)
    z_ratio = base["z_max"] / z_target
    if z_ratio <= 0.7:
        add_check(checks, "ok", "PDN 阻抗(全频段峰值)", f"max|Z| = {base['z_max']*1e3:.2f} mΩ @ {eng(base['f_max'],'Hz')} ≤ 0.7×Z_target ({z_target*1e3:.2f} mΩ)，含 ≥3 dB 余量")
    elif z_ratio <= 1.0:
        add_check(checks, "ok", "PDN 阻抗(全频段峰值)", f"max|Z| = {base['z_max']*1e3:.2f} mΩ @ {eng(base['f_max'],'Hz')} ≤ Z_target ({z_target*1e3:.2f} mΩ)")
    else:
        add_check(checks, "fail", "PDN 阻抗(全频段峰值)", f"max|Z| = {base['z_max']*1e3:.2f} mΩ @ {eng(base['f_max'],'Hz')} > Z_target ({z_target*1e3:.2f} mΩ) × {z_ratio:.2f}")

    # 反谐振/峰值提示
    over_peaks = [(f, z) for f, z in base["peaks"] if z > z_target]
    if over_peaks:
        desc = "; ".join(f"{eng(f,'Hz')}: {z*1e3:.1f} mΩ ({z/z_target:.1f}×)" for f, z in over_peaks[:4])
        add_check(checks, "fail", "阻抗峰/反谐振", desc)
    else:
        add_check(checks, "ok", "阻抗峰/反谐振", f"关心频段内无超过 Z_target 的局部峰值（最高峰 {base['peaks'][0][1]*1e3:.1f} mΩ @ {eng(base['peaks'][0][0],'Hz') if base['peaks'] else '-'}）" if base["peaks"] else "无可识别峰值")

    sr = step_response(caps, r_vrm, l_vrm, i_step, span_us, fft_points, bw_hz, rise_ns)
    if rise_ns * 1e-9 < 4 * sr["dt"]:
        add_check(checks, "warn", "时间分辨率", "上升沿未指定或不足 4 点，峰值依赖频率截断，需加密采样复核。")
    if sr["settle_exceeds_window"]:
        add_check(checks, "warn", "时窗", "分析窗内未充分建立，增大 span_us 并同比增大 fft_points 后复核。")
    if sr["v_peak_droop_mv"] <= tran_budget_mv:
        add_check(checks, "ok", "负载阶跃 Droop(FFT)", f"峰值 Droop = {sr['v_peak_droop_mv']:.1f} mV ≤ 预算 {tran_budget_mv:g} mV（ΔI={i_step:g} A）")
    else:
        add_check(checks, "fail", "负载阶跃 Droop(FFT)", f"峰值 Droop = {sr['v_peak_droop_mv']:.1f} mV > 预算 {tran_budget_mv:g} mV (×{sr['v_peak_droop_mv']/tran_budget_mv:.2f})")

    result: dict[str, Any] = {
        "tool": "pdn_decoupling",
        "schema_version": "1.0",
        "rail": rail,
        "v_nom": v_nom,
        "vrm": {"r_mohm": r_vrm * 1e3, "l_nh": l_vrm * 1e9, "bw_khz": (bw_hz / 1e3) if bw_hz else None},
        "i_step": i_step,
        "transient_budget_mv": tran_budget_mv,
        "ripple_budget_mv": ripple_budget_mv,
        "z_target_ohm": z_target,
        "band_hz": list(band),
        "capacitors": caps,
        "sweep": {"f_max_hz": base["f_max"], "z_max_ohm": base["z_max"], "peaks": [[f, z] for f, z in base["peaks"]]},
        "step": sr,
        "checks": checks,
        "suggestions": None,
    }

    if do_suggest:
        suggestions = suggest_caps(cfg, caps, cands_raw, r_vrm, l_vrm, f0, f1, ppd, band, z_target, bw_hz)
        suggestions["after"] = None
        suggestions["replay_config"] = None
        if suggestions["added"]:
            # 用最终网络重算 FFT 阶跃与检查
            final_caps = suggestions["final_caps"]
            base2 = sweep_metrics(final_caps, r_vrm, l_vrm, f0, f1, ppd, band, bw_hz)
            sr2 = step_response(final_caps, r_vrm, l_vrm, i_step, span_us, fft_points, bw_hz, rise_ns)
            after_checks = [c for c in checks if c["item"] in ("负载阶跃参数", "时间分辨率")]
            if sr2["settle_exceeds_window"]:
                add_check(after_checks, "warn", "时窗", "增补后未充分建立，需延长 FFT 时窗。")
            if base2["z_max"] <= z_target:
                add_check(after_checks, "ok", "去耦重构后-阻抗", f"max|Z| = {base2['z_max']*1e3:.2f} mΩ ≤ Z_target（改善 {((1-base2['z_max']/base['z_max'])*100):.0f}%）")
            else:
                add_check(after_checks, "fail", "去耦重构后-阻抗", f"max|Z| = {base2['z_max']*1e3:.2f} mΩ 仍高于 Z_target ({z_target*1e3:.2f} mΩ)，建议继续加电容/优化布局/加阻尼")
            if sr2["v_peak_droop_mv"] <= tran_budget_mv:
                add_check(after_checks, "ok", "去耦重构后-Droop", f"峰值 Droop = {sr2['v_peak_droop_mv']:.1f} mV ≤ 预算 {tran_budget_mv:g} mV")
            else:
                add_check(after_checks, "fail", "去耦重构后-Droop", f"峰值 Droop = {sr2['v_peak_droop_mv']:.1f} mV > 预算 {tran_budget_mv:g} mV")
            after_overall = "FAIL" if any(c["status"] == "fail" for c in after_checks) else ("WARN" if any(c["status"] == "warn" for c in after_checks) else "PASS")
            # 原配置结论不受建议影响。按输入单位重建副本，保留安装电感及剩余可增补数量。
            used = {a["name"]: a["count"] for a in suggestions["added"]}
            replay = dict(cfg, capacitors=list(cfg["capacitors"]), candidates=[])
            for raw in cands_raw:
                added = used.get(raw.get("name", "cap"), 0)
                if added:
                    part = dict(raw, count=added)
                    part.pop("max_add", None)
                    replay["capacitors"].append(part)
                candidate = dict(raw)
                if "max_add" in candidate:
                    candidate["max_add"] -= added
                replay["candidates"].append(candidate)
            suggestions["replay_config"] = replay
            suggestions["after"] = {
                "z_max_ohm": base2["z_max"],
                "f_max_hz": base2["f_max"],
                "v_peak_droop_mv": sr2["v_peak_droop_mv"],
                "t_settle_us": sr2["t_settle_us"],
                "f_ring_hz": sr2["f_ring_hz"],
                "overall": after_overall,
                "checks": after_checks,
            }
        else:
            if all(c["status"] != "fail" for c in checks):
                suggestions["note"] = "现有去耦网络已满足目标阻抗，无需增补。"
            else:
                suggestions["note"] = "贪心算法未找到有效增补（候选电容不足以压低峰值），请扩大候选清单或检查 VRM/安装电感。"
        result["suggestions"] = suggestions

    return result


def suggest_caps(cfg: dict, caps: list[dict], cands_raw: list[dict], r_vrm: float, l_vrm: float,
                 f0: float, f1: float, ppd: int, band: tuple[float, float], z_target: float,
                 bw_hz: float | None = None) -> dict:
    base_m = sweep_metrics(caps, r_vrm, l_vrm, f0, f1, ppd, band, bw_hz)
    cur_z = base_m["z_max"]
    final_caps = [dict(c) for c in caps]
    added: dict[str, dict] = {}
    additions_log: list[dict] = []
    if not cands_raw:
        return {"added": [], "log": [], "final_caps": final_caps, "before_z_max": cur_z, "note": "未提供 candidates"}
    cands = prep_caps(cands_raw)
    max_add = {}
    for raw in cands_raw:
        name = raw.get("name", "cap")
        limit = raw.get("max_add", 10 ** 6)
        if name in max_add or type(limit) is not int or limit < 0:
            raise SystemExit("候选电容需名称唯一且 max_add 为非负整数")
        max_add[name] = limit
    # 候选每次增加 1 颗
    for cand in cands:
        cand["count"] = 1
    max_steps = int(cfg.get("suggest_max_steps", 40))
    stop_target = 0.9 * z_target  # 留 1 dB 余量
    for step in range(max_steps):
        if cur_z <= stop_target:
            break
        best = None
        for cand in cands:
            if added.get(cand["name"], {}).get("count", 0) >= max_add.get(cand["name"], 10 ** 6):
                continue
            trial = [dict(c) for c in final_caps]
            # 找到同型号组并 +1，或新增组
            found = False
            for c in trial:
                if c["name"] == cand["name"] and c["esr_ohm"] == cand["esr_ohm"] and abs(c["c_eff_f"] - cand["c_eff_f"]) < 1e-15 and abs(c["l_h"] - cand["l_h"]) < 1e-18:
                    c["count"] += 1
                    found = True
                    break
            if not found:
                newc = dict(cand)
                newc["count"] = 1
                trial.append(newc)
            m = sweep_metrics(trial, r_vrm, l_vrm, f0, f1, ppd, band, bw_hz)
            z = m["z_max"]
            if best is None or z < best[0] - 1e-15:
                best = (z, cand, trial, m)
        if best is None or best[0] >= cur_z * (1 - 1e-4):
            break  # 无改善
        cur_z, cand, trial, m = best
        # 更新 final_caps 的计数
        final_caps = trial
        rec = added.setdefault(cand["name"], {"name": cand["name"], "count": 0, "c_eff_f": cand["c_eff_f"], "esr_ohm": cand["esr_ohm"], "l_h": cand["l_h"], "c_nom_uf": cand["c_nom_uf"], "derate_pct": cand["derate_pct"]})
        rec["count"] += 1
        additions_log.append({"step": step + 1, "added": cand["name"], "z_max_ohm": cur_z, "f_max_hz": m["f_max"]})
    return {
        "added": list(added.values()),
        "log": additions_log,
        "final_caps": final_caps,
        "before_z_max": base_m["z_max"],
        "before_f_max": base_m["f_max"],
    }


def render(res: dict) -> str:
    out: list[str] = []
    out.append("=" * 80)
    out.append(f"PDN 去耦与负载阶跃分析  |  轨: {res['rail']}  |  Vnom = {res['v_nom']:g} V, ΔI_step = {res['i_step']:g} A")
    out.append("=" * 80)
    zt = res["z_target_ohm"]
    out.append(f"\n[1] 目标阻抗: Z_target = ΔV_tran/ΔI_step = {res['transient_budget_mv']:g} mV / {res['i_step']:g} A = {zt*1e3:.2f} mΩ")
    vr = res.get("vrm", {})
    bw_txt = f", BW = {vr.get('bw_khz'):g} kHz" if vr.get("bw_khz") else ""
    out.append(
        f"    评估频段: {eng(res['band_hz'][0],'Hz')} ~ {eng(res['band_hz'][1],'Hz')}；"
        f"VRM: R = {vr.get('r_mohm', 0):g} mΩ, L = {vr.get('l_nh', 0):g} nH{bw_txt}"
    )
    rows = []
    for c in res["capacitors"]:
        rows.append(
            [
                c["name"],
                f"{c['c_nom_uf']:g}",
                f"{c['derate_pct']:g}%",
                f"{c['c_eff_f']*1e6:.3g}",
                f"{c['esr_ohm']*1e3:.2f}",
                f"{c['l_h']*1e9:.2f}",
                c["count"],
                eng(c["srf_hz"], "Hz") if math.isfinite(c["srf_hz"]) else "-",
            ]
        )
    out.append("\n[2] 去耦电容配置（有效容值已按 derate 修正）")
    out.append(table(["电容组", "Cnom(µF)", "降额", "Ceff(µF)", "ESR(mΩ)", "L总(nH)", "数量", "SRF"], rows))

    sw = res["sweep"]
    out.append("\n[3] 阻抗扫描结果")
    out.append(f"    max|Z_PDN|（关心频段） = {sw['z_max_ohm']*1e3:.2f} mΩ @ {eng(sw['f_max_hz'],'Hz')}   (Z_target = {zt*1e3:.2f} mΩ)")
    if sw["peaks"]:
        out.append("    局部阻抗峰（前 8，按幅值降序）:")
        rows = []
        for f, z in sw["peaks"]:
            rows.append([eng(f, "Hz"), f"{z*1e3:.2f}", f"{z/zt:.2f}×", "OVER" if z > zt else "ok"])
        out.append("    " + table(["频率", "|Z|(mΩ)", "相对Ztarget", "状态"], rows).replace("\n", "\n    "))

    sr = res["step"]
    out.append("\n[4] 负载阶跃时域响应（Z_PDN 逆 FFT，周期梯形电流，线性模型）")
    rows = [
        ["上升时间", f"{sr['step_rise_ns']:g} ns", "每半周期切换一次负载"],
        ["峰值 Droop（下冲）", f"{sr['v_peak_droop_mv']:.1f} mV", f"预算 {res['transient_budget_mv']:g} mV"],
        ["卸载过冲", f"{sr['v_overshoot_mv']:.1f} mV", ""],
        ["峰值时间", f"{sr['t_peak_us']:.2f} µs", ""],
        ["建立时间（偏离 <5% 峰值）", ("≥ FFT 周期的 1/4（未完全建立）" if sr.get("settle_exceeds_window") else f"{sr['t_settle_us']:.2f} µs"), ""],
        ["稳态直流压降（VRM 电阻项）", f"{sr['v_final_mv']:.2f} mV", ""],
        ["振铃频率（估计）", (eng(sr["f_ring_hz"], "Hz") if sr["f_ring_hz"] else "-"), ""],
        ["FFT 设置", f"N={sr['n']}, dt={eng(sr['dt'],'s')}, df={eng(sr['df'],'Hz')}", ""],
    ]
    out.append(table(["指标", "值", "备注"], rows))

    if res.get("suggestions") is not None:
        sg = res["suggestions"]
        out.append("\n[5] 去耦网络增补建议（--suggest）")
        if sg.get("added"):
            rows = []
            for a in sg["added"]:
                rows.append([a["name"], f"{a['c_eff_f']*1e6:.3g} µF (eff)", f"+{a['count']} 颗", f"{a['esr_ohm']*1e3:.1f} mΩ", f"{a['l_h']*1e9:.2f} nH"])
            out.append(table(["建议新增/追加的电容", "有效容值", "数量", "ESR", "L总"], rows))
            if sg.get("after"):
                after = sg["after"]
                rows = [
                    ["max|Z|", f"{sg['before_z_max']*1e3:.2f} mΩ", f"{after['z_max_ohm']*1e3:.2f} mΩ", f"{after['z_max_ohm']/zt:.2f}× Ztarget"],
                    ["峰值 Droop", f"{sr['v_peak_droop_mv']:.2f} mV", f"{after['v_peak_droop_mv']:.2f} mV", f"预算 {res['transient_budget_mv']:g} mV"],
                ]
                out.append("    增补前后对比:")
                out.append("    " + table(["指标", "增补前", "增补后", "说明"], rows).replace("\n", "\n    "))
        if sg.get("note"):
            out.append("    " + sg["note"])

    out.append("\n[检查项]")
    rows = [[c["status"].upper(), c["item"], c["detail"]] for c in res["checks"]]
    out.append(table(["状态", "检查项", "说明"], rows))
    overall = "FAIL" if any(c["status"] == "fail" for c in res["checks"]) else ("WARN" if any(c["status"] == "warn" for c in res["checks"]) else "PASS")
    res["overall"] = overall
    out.append("\n" + "=" * 80)
    out.append(f"总体结论(原始配置): {overall}   (集总参数模型；高频需 3D EM/厂商 PDN 模型与实测确认)")
    sg = res.get("suggestions")
    if sg and sg.get("after"):
        out.append(f"总体结论(增补后配置): {sg['after'].get('overall', '-')}")
    out.append("=" * 80)
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="PDN 去耦网络分析 + FFT 负载阶跃 + 去耦增补建议")
    ap.add_argument("input", help="PDN 配置 JSON 文件")
    ap.add_argument("--suggest", action="store_true", help="自动增补候选电容（贪心）")
    ap.add_argument("--save-suggested", metavar="FILE", help="将增补方案另存为可重跑的输入 JSON，同时启用 --suggest")
    ap.add_argument("--json", dest="json_out", help="输出 JSON 结果文件")
    args = ap.parse_args(argv)
    paths = [Path(x).resolve() for x in (args.input, args.json_out, args.save_suggested) if x]
    if len(set(paths)) != len(paths):
        ap.error("输入、结果和增补配置需要使用不同文件名")
    if args.save_suggested and Path(args.save_suggested).exists():
        ap.error("增补配置文件已存在，请使用新文件名")
    cfg = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
    res = analyze(cfg, do_suggest=args.suggest or bool(args.save_suggested))
    if args.save_suggested:
        replay = res["suggestions"]["replay_config"]
        if replay is not None:
            dest = Path(args.save_suggested)
            dest.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(replay, ensure_ascii=False, indent=2, allow_nan=False)
            with dest.open("x", encoding="utf-8") as stream:
                stream.write(payload)
            print(f"增补方案已另存到 {dest}，请单独复算。")
        else:
            print("本次未增补，未创建配置文件。")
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
