#!/usr/bin/env python3
"""电源树预算 / 效率链 / 热估算 / 上电时序检查。

用法:
    python power_tree.py assets/power_tree_example.json
    python power_tree.py my_tree.json --json out/tree_result.json

仅依赖 Python 3 标准库；YAML 输入需要 PyYAML（可选）。
退出码: 0 = 无 FAIL（可有 WARN）；1 = 存在 FAIL；2 = 输入/结构错误。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

try:  # Windows 控制台 UTF-8 输出
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def load_data(path: str) -> dict:
    p = Path(path)
    text = p.read_text(encoding="utf-8-sig")
    if p.suffix.lower() in (".yaml", ".yml"):
        try:
            import yaml  # type: ignore
        except Exception as exc:  # pragma: no cover
            raise SystemExit(f"读取 YAML 需要 PyYAML（pip install pyyaml）：{exc}")
        data = yaml.safe_load(text)
    else:
        data = json.loads(text)
    if not isinstance(data, dict):
        raise SystemExit("输入文件顶层必须是对象（JSON object）")
    return data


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
    sep = "  "
    lines = [sep.join(pad(headers[i], widths[i]) for i in range(cols))]
    lines.append(sep.join("-" * widths[i] for i in range(cols)))
    for r in rows:
        lines.append(sep.join(pad(r[i] if i < len(r) else "", widths[i]) for i in range(cols)))
    return "\n".join(lines)


def fnum(x: float, nd: int = 3) -> str:
    if x is None:
        return "-"
    if x == 0:
        return "0"
    if abs(x) >= 1000 or abs(x) < 0.001:
        return f"{x:.{nd}e}"
    return f"{x:.{nd}g}"


def eff_of(stage: dict, key: str, default: float = 0.9) -> float:
    e = stage.get("efficiency", stage.get("eff", default))
    if isinstance(e, dict):
        for k in (key, "nom", "full", "typical"):
            if k in e and e[k]:
                return float(e[k])
        if e:
            return float(next(iter(e.values())))
        return default
    return float(e) if e else default


class Node:
    def __init__(self, stage: dict):
        self.s = stage
        self.id = stage.get("id") or stage.get("name")
        self.name = stage.get("name", self.id)
        self.type = stage.get("type", "unknown")
        self.v_out = float(stage.get("v_out", 0.0))
        self.i_max = float(stage["i_max"]) if stage.get("i_max") is not None else None
        self.loads = stage.get("loads", []) or []
        self.parent: tuple[str, Any] | None = None  # ("source", dict) | ("stage", Node)
        self.children: list["Node"] = []
        self.iout_avg = 0.0
        self.iout_peak = 0.0
        self.iout_sleep = 0.0
        self.iin_avg = 0.0
        self.iin_peak = 0.0
        self.iin_sleep = 0.0
        self.pin_avg = 0.0
        self.pout_avg = 0.0
        self.ploss = 0.0
        self.tj: float | None = None
        self.checks: list[dict] = []


def add_check(checks: list[dict], status: str, item: str, detail: str) -> None:
    checks.append({"status": status, "item": item, "detail": detail})


def analyze(data: dict) -> dict:
    sources: list[dict] = data.get("sources", []) or []
    stages_raw: list[dict] = data.get("stages", []) or []
    if not sources or not stages_raw:
        raise SystemExit("电源树需要至少一个 sources 和一个 stages 节点")
    ambient = float(data.get("ambient_c", data.get("ambient", 25.0)))
    if not math.isfinite(ambient):
        raise SystemExit("环境温度需为有限数值")
    for item in sources + stages_raw:
        for key in ("i_max", "v_out", "v_in_min", "v_in_max", "rth_ja", "iq_ma",
                    "enable_delay_ms", "soft_start_ms", "dropout_mv", "ta_c", "tj_max", "sequence_order"):
            if item.get(key) is None:
                continue
            x = float(item[key])
            if not math.isfinite(x) or (key not in ("ta_c", "tj_max") and x < 0) or (
                    key in ("i_max", "v_out", "v_in_min", "v_in_max", "rth_ja") and x == 0):
                raise SystemExit(f"{item.get('id')} 的 {key} 超出范围")
        if float(item.get("v_in_min") or 0) > float(item.get("v_in_max") or math.inf):
            raise SystemExit("v_in_min 应 ≤ v_in_max")
    for src in sources:
        vn = float(src.get("v_nom", src.get("v_min", 0)))
        lo, hi = float(src.get("v_min", vn)), float(src.get("v_max", vn))
        if not (0 < lo <= vn <= hi < math.inf):
            raise SystemExit("输入源需满足 0 < v_min ≤ v_nom ≤ v_max")
    for st in stages_raw:
        efficiency = st.get("efficiency", st.get("eff", 0.9))
        vals = efficiency.values() if isinstance(efficiency, dict) else [efficiency]
        if not vals or any(not 0 < float(v) <= 1 for v in vals):
            raise SystemExit("efficiency 必须为 (0,1] 的小数")
        if "sequence_order" in st and type(st["sequence_order"]) is not int:
            raise SystemExit("sequence_order 需为整数")
        if not isinstance(st.get("enable_after", []), list):
            raise SystemExit("enable_after 必须为列表")


    src_by_id = {s.get("id", s.get("name")): s for s in sources}
    if len(src_by_id) != len(sources) or not all(src_by_id):
        raise SystemExit("source.id 重复或缺失")
    nodes = [Node(st) for st in stages_raw]
    node_by_id = {n.id: n for n in nodes}
    out_rails = {n.s.get("output", n.id): n for n in nodes}
    for n in nodes:
        n.id = n.id or n.s.get("output")
    # 结构校验：id / output 唯一、v_out 为正、输出轨不与源 id 冲突（避免静默错连）
    if any(not n.id for n in nodes):
        raise SystemExit("每个 stage 需要 id（或 name/output）")
    ids = [n.id for n in nodes]
    dup_ids = sorted({i for i in ids if ids.count(i) > 1})
    if dup_ids:
        raise SystemExit(f"stages 的 id 重复: {', '.join(dup_ids)}")
    if any(n.v_out <= 0 for n in nodes):
        bad = [n.id for n in nodes if n.v_out <= 0]
        raise SystemExit(f"stage.v_out 必须为正数: {', '.join(bad)}")
    outputs = [n.s["output"] for n in nodes if n.s.get("output") is not None]
    dup_out = sorted({o for o in outputs if outputs.count(o) > 1})
    if dup_out:
        raise SystemExit(f"stages 的 output 轨名重复: {', '.join(dup_out)}")
    overlap = sorted(set(outputs) & set(src_by_id))
    if overlap:
        raise SystemExit(f"stage.output 与 source.id 同名，无法区分供电来源: {', '.join(overlap)}")
    # 重新建立映射（个别节点未写 id 时用 output 兜底）
    node_by_id = {n.id: n for n in nodes}
    out_rails = {}
    for n in nodes:
        for alias in (n.id, n.s.get("output") or n.id):
            if alias in src_by_id or (alias in out_rails and out_rails[alias] is not n):
                raise SystemExit(f"节点 id 与输出轨或输入源重名: {alias}")
        out_rails[n.id] = n
        if n.s.get("output"):
            out_rails[n.s["output"]] = n

    global_checks: list[dict] = []
    # 解析输入来源
    for n in nodes:
        inp = n.s.get("input")
        if inp is None:
            raise SystemExit(f"节点 {n.id} 缺少 input 字段")
        if inp in src_by_id:
            n.parent = ("source", src_by_id[inp])
        elif inp in out_rails:
            parent = out_rails[inp]
            if parent is n:
                global_checks.append({"status": "fail", "item": "电源树连接", "detail": f"{n.id} 的输入指向自己"})
                continue
            n.parent = ("stage", parent)
            parent.children.append(n)
        else:
            global_checks.append(
                {"status": "fail", "item": "电源树连接", "detail": f"{n.id} 的 input='{inp}' 未匹配任何 source 或 stage output"}
            )

    # 逆拓扑序（子节点先算）：DFS 检测环
    order: list[Node] = []
    state: dict[str, int] = {}

    def post(n: Node) -> None:
        st = state.get(n.id, 0)
        if st == 1:
            global_checks.append({"status": "fail", "item": "电源树连接", "detail": f"检测到环路，涉及 {n.id}"})
            return
        if st == 2:
            return
        state[n.id] = 1
        for c in n.children:
            post(c)
        state[n.id] = 2
        order.append(n)

    for n in nodes:
        post(n)

    def parent_vin(parent: tuple[str, Any] | None) -> tuple[float | None, float | None, float | None]:
        """返回 (vin_nom, vin_min, vin_max)，来自上游源或上游级输出。"""
        if parent is None:
            return None, None, None
        kind, obj = parent
        if kind == "source":
            vn = float(obj.get("v_nom", obj.get("v_min", 0.0)))
            return vn, float(obj.get("v_min", vn)), float(obj.get("v_max", vn))
        vin = float(obj.v_out)
        return vin, vin, vin

    # 按逆拓扑序计算（叶子在前）
    for n in order:
        s = n.s
        vin_nom, vin_pmin, vin_pmax = parent_vin(n.parent)
        # 负载电流由实际供电电压决定，v_in_min 是器件额定边界。
        vin_min_eff = vin_pmin or vin_nom or 1.0
        if vin_nom is None:
            vin_nom = vin_min_eff
        eff_nom = eff_of(s, "nom")
        eff_peak = eff_of(s, "peak", eff_nom)
        eff_light = eff_of(s, "light", eff_nom)
        iq_a = float(s.get("iq_ma", 0.0)) / 1000.0

        # 本级负载（含动态）
        own_avg = own_peak = own_sleep = 0.0
        for ld in n.loads:
            i_avg = float(ld.get("i_avg", ld.get("i_nom", ld.get("i_typical", 0.0))))
            i_peak = float(ld.get("i_peak", i_avg))
            i_sleep = float(ld.get("i_sleep", 0.0))
            if not any(k in ld for k in ("i_avg", "i_nom", "i_typical")):
                raise SystemExit(f"{n.id} 缺少负载平均电流 i_avg")
            if not (0 <= i_avg <= i_peak < math.inf and 0 <= i_sleep <= i_peak):
                raise SystemExit(f"{n.id} 负载电流需非负且不超过 i_peak")
            if ld.get("duty") is not None and not 0 <= float(ld["duty"]) <= 1:
                raise SystemExit("duty 需在 [0,1]")
            own_avg += i_avg
            own_peak += max(i_peak, i_avg)
            own_sleep += i_sleep
        child_avg = sum(c.iin_avg for c in n.children)
        child_peak = sum(c.iin_peak for c in n.children)
        child_sleep = sum(c.iin_sleep for c in n.children)

        n.iout_avg = own_avg + child_avg
        n.iout_peak = own_peak + child_peak
        n.iout_sleep = own_sleep + child_sleep

        n.pout_avg = n.v_out * n.iout_avg
        pout_peak = n.v_out * n.iout_peak
        pout_sleep = n.v_out * n.iout_sleep

        kind = n.type.lower()
        if kind == "ldo":
            n.iin_avg = n.iout_avg + iq_a
            n.iin_peak = n.iout_peak + iq_a
            n.iin_sleep = n.iout_sleep + iq_a
            n.pin_avg = vin_nom * n.iin_avg
        else:
            if "efficiency" not in s and "eff" not in s:
                add_check(n.checks, "warn", "效率输入", "未提供效率，暂用 90%，请按负载和温度复核")
            n.pin_avg = n.pout_avg / eff_nom + vin_nom * iq_a
            n.iin_avg = n.pin_avg / vin_nom
            n.iin_peak = pout_peak / eff_peak / vin_min_eff + iq_a
            n.iin_sleep = pout_sleep / eff_light / vin_nom + iq_a
        if vin_pmin is not None and kind in ("ldo", "buck"):
            headroom = vin_pmin - n.v_out
            if headroom <= 0 or headroom * 1000 + 1e-9 < float(s.get("dropout_mv", 0)):
                add_check(n.checks, "fail", "压差", f"最低输入与输出之差 {headroom*1000:.3g} mV，不足以稳压")
            elif kind == "ldo" and "dropout_mv" not in s:
                add_check(n.checks, "warn", "压差", "未给 LDO 在目标温度和峰值负载下的 dropout_mv")
        if vin_pmax is not None and kind == "boost" and vin_pmax >= n.v_out:
            add_check(n.checks, "fail", "拓扑可行性", "上游最高输入达到或超过 Boost 输出，检查旁路及升降压需求")
        n.ploss = n.pin_avg - n.pout_avg

        # 检查: 输入电压
        if s.get("v_in_min") is not None and vin_pmin is not None and vin_pmin < float(s["v_in_min"]):
            add_check(
                n.checks,
                "fail",
                "输入欠压",
                f"上游最小 {vin_pmin:g} V < 本级 v_in_min {float(s['v_in_min']):g} V",
            )
        if s.get("v_in_max") is not None and vin_pmax is not None and vin_pmax > float(s["v_in_max"]):
            add_check(
                n.checks,
                "fail",
                "输入过压",
                f"上游最大 {vin_pmax:g} V > 本级 v_in_max {float(s['v_in_max']):g} V",
            )

        # 检查: 电流利用率
        if n.i_max:
            util = n.iout_peak / n.i_max
            if util > 1.0:
                add_check(n.checks, "fail", "输出电流能力", f"峰值 {n.iout_peak:.3g} A > I_max {n.i_max:g} A ({util*100:.0f}%)")
            elif util > 0.8:
                add_check(n.checks, "warn", "输出电流能力", f"峰值利用率 {util*100:.0f}% (>80%)")
            else:
                add_check(n.checks, "ok", "输出电流能力", f"峰值利用率 {util*100:.0f}%")

        # 检查: 热
        rth = s.get("rth_ja")
        tj_max = s.get("tj_max")
        ta = float(s.get("ta_c", ambient))
        if rth is not None and tj_max is not None and n.ploss >= 0:
            thermal_loss = n.ploss
            if kind == "ldo" and vin_pmax is not None:
                thermal_loss = vin_pmax * n.iin_avg - n.pout_avg
            n.tj = ta + thermal_loss * float(rth)
            margin = float(tj_max) - n.tj
            if n.tj > float(tj_max):
                add_check(n.checks, "fail", "结温", f"Tj {n.tj:.1f} °C > Tj_max {float(tj_max):g} °C (热估算损耗 {thermal_loss:.3g} W, RθJA {float(rth):g})")
            elif margin < 10:
                add_check(n.checks, "warn", "结温", f"Tj {n.tj:.1f} °C，距 Tj_max 仅 {margin:.1f} °C")
            else:
                add_check(n.checks, "ok", "结温", f"Tj {n.tj:.1f} °C，余量 {margin:.1f} °C")

    # 检查: 源能力
    src_loads: dict[str, dict[str, float]] = {}
    for n in nodes:
        if n.parent and n.parent[0] == "source":
            sid = n.parent[1].get("id", n.parent[1].get("name"))
            d = src_loads.setdefault(sid, {"avg": 0.0, "peak": 0.0, "sleep": 0.0, "p_avg": 0.0})
            d["avg"] += n.iin_avg
            d["peak"] += n.iin_peak
            d["sleep"] += n.iin_sleep
            d["p_avg"] += n.pin_avg

    source_rows = []
    for s in sources:
        sid = s.get("id", s.get("name"))
        d = src_loads.get(sid, {"avg": 0.0, "peak": 0.0, "sleep": 0.0, "p_avg": 0.0})
        imax = s.get("i_max")
        status = "ok"
        detail = ""
        if imax:
            util = d["peak"] / float(imax)
            if util > 1.0:
                status, detail = "fail", f"峰值 {d['peak']:.3g} A > 源上限 {float(imax):g} A ({util*100:.0f}%)"
            elif util > 0.8:
                status, detail = "warn", f"峰值利用率 {util*100:.0f}% (>80%)"
            else:
                status, detail = "ok", f"峰值利用率 {util*100:.0f}%"
            add_check(global_checks, status, f"输入源 {sid}", detail)
        source_rows.append(
            {
                "id": sid,
                "v_nom": float(s.get("v_nom", s.get("v_min", 0.0))),
                "i_sleep": d["sleep"],
                "i_avg": d["avg"],
                "i_peak": d["peak"],
                "p_avg": d["p_avg"],
                "i_max": imax,
                "status": status,
                "detail": detail,
            }
        )

    # 上电时序检查
    seq_rows: list[dict] = []
    seq_checks: list[dict] = []
    by_order = sorted(
        nodes,
        key=lambda n: (n.s.get("sequence_order", 10**6), n.id),
    )
    explicit = [n for n in nodes if n.s.get("sequence_order") is not None]
    # 含供电父节点与 EN/PG 的依赖排序，不以同序号的字母顺序替代实际先后。
    from graphlib import TopologicalSorter, CycleError
    graph = TopologicalSorter()
    for n in nodes:
        deps = []
        if n.parent and n.parent[0] == "stage":
            deps.append(n.parent[1].id)
        for dep in n.s.get("enable_after", []):
            if dep in out_rails:
                deps.append(out_rails[dep].id)
            elif not explicit:
                add_check(seq_checks, "fail", "上电时序", f"{n.id} 的依赖 {dep} 未找到")
        graph.add(n.id, *deps)
    try:
        suggested = [node_by_id[key] for key in graph.static_order()]
    except CycleError as exc:
        add_check(seq_checks, "fail", "上电时序", f"供电及使能依赖成环 {exc.args[1]}")
        suggested = []
    if explicit:
        if len(explicit) < len(nodes):
            add_check(seq_checks, "warn", "上电时序", "部分级缺少 sequence_order，不能确认实际先后")
        for n in nodes:
            deps = n.s.get("enable_after", []) or []
            for dep in deps:
                target = node_by_id.get(dep) or out_rails.get(dep)
                if target is None:
                    seq_checks.append({"status": "fail", "item": "上电时序", "detail": f"{n.id} 的 enable_after='{dep}' 不存在"})
                elif "sequence_order" not in target.s or "sequence_order" not in n.s:
                    continue
                elif target.s["sequence_order"] >= n.s["sequence_order"]:
                    seq_checks.append(
                        {"status": "fail", "item": "上电时序", "detail": f"{n.id}(顺序 {n.s.get('sequence_order')}) 依赖 {target.id}(顺序 {target.s.get('sequence_order')})，但依赖项未先上电"}
                    )
                else:
                    seq_checks.append({"status": "ok", "item": "上电时序", "detail": f"{n.id} 依赖 {target.id} 满足先后关系"})
        # 使能依赖是否与其直接上游一致（仅提示）
        for n in nodes:
            if n.parent and n.parent[0] == "stage":
                pnode = n.parent[1]
                deps = n.s.get("enable_after", []) or []
                if n in explicit and pnode in explicit and n.s["sequence_order"] <= pnode.s["sequence_order"]:
                    add_check(seq_checks, "warn", "上电时序", f"{n.id} 未晚于上游 {pnode.id}，需验证 UVLO 及同步启动")
                if deps and pnode.id not in deps and pnode.s.get("output") not in deps:
                    seq_checks.append(
                        {"status": "warn", "item": "上电时序", "detail": f"{n.id} 的上游 {pnode.id} 未出现在 enable_after 中，确认是否允许先于上游使能"}
                    )
        t = 0.0
        for i, n in enumerate(by_order):
            delay = float(n.s.get("enable_delay_ms", 0.0))
            t += delay
            seq_rows.append(
                {
                    "order": n.s.get("sequence_order", "-"),
                    "id": n.id,
                    "rail": n.s.get("output", "-"),
                    "v_out": n.v_out,
                    "delay_ms": delay,
                    "cum_ms": t,
                    "enable_after": ",".join(n.s.get("enable_after", []) or []) or "-",
                    "soft_start_ms": n.s.get("soft_start_ms"),
                }
            )
    else:
        seq_checks.append({"status": "warn", "item": "上电时序", "detail": "未提供 sequence_order；建议显式给出上电顺序与 enable_after 依赖"})
        t = 0.0
        for i, n in enumerate(suggested):
            delay = float(n.s.get("enable_delay_ms", 0.0))
            t += delay
            seq_rows.append(
                {
                    "order": i + 1,
                    "id": n.id,
                    "rail": n.s.get("output", "-"),
                    "v_out": n.v_out,
                    "delay_ms": delay,
                    "cum_ms": t,
                    "enable_after": ",".join(n.s.get("enable_after", []) or []) or "-",
                    "soft_start_ms": n.s.get("soft_start_ms"),
                }
            )

    # 汇总
    total_pin = sum(r["p_avg"] for r in source_rows)
    terminal_p = 0.0
    for n in nodes:
        for ld in n.loads:
            iavg = float(ld.get("i_avg", ld.get("i_nom", ld.get("i_typical", 0.0))))
            terminal_p += n.v_out * iavg
    eta_total = (terminal_p / total_pin) if total_pin > 0 else None
    if any(c["status"] == "fail" and c["item"] == "电源树连接" for c in global_checks):
        eta_total = None

    all_checks: list[dict] = []
    for n in nodes:
        for c in n.checks:
            cc = dict(c)
            cc["detail"] = f"[{n.id}] {cc['detail']}"
            all_checks.append(cc)
    all_checks.extend(global_checks)
    all_checks.extend(seq_checks)

    if any(c["status"] == "fail" for c in all_checks):
        overall = "FAIL"
    elif any(c["status"] == "warn" for c in all_checks):
        overall = "WARN"
    else:
        overall = "PASS"

    def _loads(node: "Node") -> list[dict]:
        out_loads: list[dict] = []
        for ld in node.loads:
            iavg = float(ld.get("i_avg", ld.get("i_nom", ld.get("i_typical", 0.0))))
            out_loads.append(
                {
                    "name": ld.get("name", "load"),
                    "i_avg": iavg,
                    "i_peak": float(ld.get("i_peak", iavg)),
                    "i_sleep": float(ld.get("i_sleep", 0.0)),
                    "duty": ld.get("duty"),
                    "di_dt_a_us": ld.get("di_dt_a_us"),
                }
            )
        return out_loads

    return {
        "tool": "power_tree",
        "schema_version": "1.0",
        "project": data.get("project", ""),
        "ambient_c": ambient,
        "stages": [
            {
                "id": n.id,
                "name": n.name,
                "type": n.type,
                "input": n.s.get("input"),
                "output": n.s.get("output", n.id),
                "v_out": n.v_out,
                "vin_nom": parent_vin(n.parent)[0],
                "iout_avg": n.iout_avg,
                "iout_peak": n.iout_peak,
                "iout_sleep": n.iout_sleep,
                "i_max": n.i_max,
                "util_peak": (n.iout_peak / n.i_max) if n.i_max else None,
                "iin_avg": n.iin_avg,
                "iin_peak": n.iin_peak,
                "iin_sleep": n.iin_sleep,
                "pout_avg": n.pout_avg,
                "pin_avg": n.pin_avg,
                "ploss": n.ploss,
                "tj": n.tj,
                "loads": _loads(n),
                "checks": n.checks,
            }
            for n in nodes
        ],
        "sources": source_rows,
        "sequencing": seq_rows,
        "total_input_power_w": total_pin,
        "terminal_load_power_w": terminal_p,
        "overall_efficiency": eta_total,
        "checks": all_checks,
        "overall": overall,
    }


def render(res: dict) -> str:
    out: list[str] = []
    out.append("=" * 78)
    out.append(f"电源树预算分析  |  {res.get('project', '')}  |  Ta = {res['ambient_c']:g} °C")
    out.append("=" * 78)

    out.append("\n[1] 各级电源节点")
    rows = []
    for s in res["stages"]:
        util = f"{s['util_peak']*100:.0f}%" if s["util_peak"] is not None else "-"
        tj = f"{s['tj']:.1f}" if s["tj"] is not None else "-"
        vin = f"{s['vin_nom']:.2f}" if s["vin_nom"] is not None else "-"
        rows.append(
            [
                s["id"],
                s["type"],
                f"{vin}→{s['v_out']:g}",
                f"{s['iout_avg']:.3g}",
                f"{s['iout_peak']:.3g}",
                f"{s['i_max']:g}" if s["i_max"] else "-",
                util,
                f"{s['ploss']:.3g}",
                tj,
            ]
        )
    out.append(
        table(
            ["节点", "拓扑", "Vin→Vout(V)", "Iout均(A)", "Iout峰(A)", "Imax(A)", "峰值利用", "损耗(W)", "Tj(°C)"],
            rows,
        )
    )

    out.append("\n[2] 输入源汇总")
    rows = []
    for r in res["sources"]:
        rows.append(
            [
                r["id"],
                f"{r['v_nom']:g}",
                f"{r['i_avg']:.3g}",
                f"{r['i_peak']:.3g}",
                f"{r['i_max']:g}" if r["i_max"] else "-",
                f"{r['p_avg']:.3g}",
                r["status"].upper(),
            ]
        )
    out.append(table(["源", "Vnom(V)", "Iin均(A)", "Iin峰(A)", "Imax(A)", "Pin均(W)", "状态"], rows))
    eta = res["overall_efficiency"]
    out.append(
        f"\n整机效率(终端负载功率/输入功率) ≈ {eta*100:.1f}%   总输入功率 ≈ {res['total_input_power_w']:.3g} W"
        if eta is not None
        else f"\n总输入功率 ≈ {res['total_input_power_w']:.3g} W"
    )

    out.append("\n[3] 建议上电时序")
    rows = []
    for r in res["sequencing"]:
        rows.append(
            [
                r["order"],
                r["id"],
                r["rail"],
                f"{r['v_out']:g}",
                r["enable_after"],
                f"{r['delay_ms']:g}" if r["delay_ms"] else "-",
                f"{r['soft_start_ms']:g}" if r["soft_start_ms"] is not None else "-",
            ]
        )
    out.append(table(["顺序", "节点", "输出轨", "Vout(V)", "依赖(enable_after)", "延时(ms)", "软启动(ms)"], rows))

    out.append("\n[4] 检查项")
    rows = []
    for c in res["checks"]:
        rows.append([c["status"].upper(), c["item"], c["detail"]])
    out.append(table(["状态", "检查项", "说明"], rows))

    out.append("\n" + "=" * 78)
    out.append(f"总体结论: {res['overall']}   (脚本结果为一阶估算，器件参数以 datasheet 为准)")
    out.append("=" * 78)
    return "\n".join(out)


def _finite(o: Any) -> Any:
    """把非有限浮点数（inf/nan）转为 None，保证输出是严格合法 JSON。"""
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: _finite(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_finite(v) for v in o]
    return o


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="电源树预算 / 效率链 / 热 / 时序检查")
    ap.add_argument("input", help="电源树 JSON/YAML 文件")
    ap.add_argument("--json", dest="json_out", help="输出 JSON 结果到文件")
    args = ap.parse_args(argv)
    data = load_data(args.input)
    res = analyze(data)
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
