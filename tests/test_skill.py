"""回归测试：验证 power-design-assistant 的脚本、JSON 契约与文档结构。

运行:
    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import importlib.util
import json
import math
import os
import py_compile
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def run_script(script: str, *args: object, cwd: Path = ROOT) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(SCRIPTS / script), *[str(a) for a in args]]
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    return subprocess.run(
        cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=120
    )


def load_strict_json(path: Path) -> dict:
    """加载 JSON 并拒绝 NaN / Infinity（确保是严格合法 JSON，便于智能体/其他语言解析）。"""

    def bad_const(token: str):
        raise AssertionError(f"JSON 含非法常量: {token}")

    return json.loads(Path(path).read_text(encoding="utf-8"), parse_constant=bad_const)


def load_module(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / filename)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class TestStructure(unittest.TestCase):
    def test_skill_frontmatter_and_links(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
        self.assertIsNotNone(m, "SKILL.md 缺少 YAML frontmatter")
        fm = m.group(1)
        name = re.search(r"^name:\s*(.+)$", fm, re.M)
        desc = re.search(r"^description:\s*(.+)$", fm, re.M)
        self.assertIsNotNone(name)
        self.assertIsNotNone(desc)
        self.assertRegex(name.group(1).strip(), r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
        self.assertLessEqual(len(desc.group(1).strip()), 1024)
        self.assertLess(len(text.splitlines()), 500, "SKILL.md 应保持精简（<500 行）")

    def test_referenced_files_exist(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        refs = set(re.findall(r"`((?:scripts|references|assets)/[A-Za-z0-9_./-]+)`", text))
        self.assertTrue(refs, "未在 SKILL.md 中找到资源引用")
        for rel in sorted(refs):
            self.assertTrue((ROOT / rel).exists(), f"SKILL.md 引用的文件不存在: {rel}")

    def test_required_files(self):
        for rel in [
            "README.md",
            "LICENSE",
            ".gitignore",
            "references/sources.md",
            "assets/design_report_template.md",
            "assets/design_review_checklist.md",
            "assets/power_tree_example.json",
            "assets/pdn_example.json",
        ]:
            self.assertTrue((ROOT / rel).exists(), f"缺少文件: {rel}")

    def test_scripts_compile(self):
        for p in sorted(SCRIPTS.glob("*.py")):
            py_compile.compile(str(p), doraise=True)


class TestPowerTree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "tree.json"
        cls.proc = run_script("power_tree.py", "assets/power_tree_example.json", "--json", cls.out)
        cls.data = load_strict_json(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_example_pass(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stdout + self.proc.stderr)
        self.assertIn("总体结论: PASS", self.proc.stdout)
        self.assertEqual(self.data["tool"], "power_tree")
        self.assertEqual(self.data["overall"], "PASS")
        self.assertEqual(len(self.data["stages"]), 3)
        self.assertAlmostEqual(self.data["overall_efficiency"], 0.8654, places=2)
        # 电源树连接与负载数据完整（用于后续自动画图/解析）
        ids = {s["id"] for s in self.data["stages"]}
        self.assertEqual(ids, {"U1", "U2", "U3"})
        u2 = next(s for s in self.data["stages"] if s["id"] == "U2")
        self.assertEqual(u2["output"], "1V2")
        self.assertEqual(u2["loads"][0]["name"], "SoC Core")
        self.assertAlmostEqual(u2["loads"][0]["i_peak"], 3.2)
        self.assertEqual([r["id"] for r in self.data["sequencing"]], ["U2", "U1", "U3"])

    def test_overload_fails(self):
        data = json.loads((ROOT / "assets/power_tree_example.json").read_text(encoding="utf-8"))
        data["stages"][0]["i_max"] = 1.0
        with tempfile.TemporaryDirectory() as td:
            inp = Path(td) / "over.json"
            out = Path(td) / "res.json"
            inp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            proc = run_script("power_tree.py", inp, "--json", out)
            res = load_strict_json(out)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(res["overall"], "FAIL")
        self.assertTrue(any(c["status"] == "fail" and c["item"] == "输出电流能力" for c in res["checks"]))

    def test_sequence_conflict_fails(self):
        data = json.loads((ROOT / "assets/power_tree_example.json").read_text(encoding="utf-8"))
        # U1 顺序 2 依赖 U3 顺序 3 → 时序冲突
        data["stages"][1]["enable_after"] = ["U3"]
        with tempfile.TemporaryDirectory() as td:
            inp = Path(td) / "seq.json"
            inp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            proc = run_script("power_tree.py", inp)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("上电时序", proc.stdout)

    def test_unknown_input_fails(self):
        data = json.loads((ROOT / "assets/power_tree_example.json").read_text(encoding="utf-8"))
        data["stages"][0]["input"] = "NO_SUCH_RAIL"
        with tempfile.TemporaryDirectory() as td:
            inp = Path(td) / "bad.json"
            inp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            proc = run_script("power_tree.py", inp)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("未匹配", proc.stdout)

    def test_self_loop_fails(self):
        data = json.loads((ROOT / "assets/power_tree_example.json").read_text(encoding="utf-8"))
        data["stages"][2]["input"] = "1V8"  # U3 的输出轨，自己指向自己
        with tempfile.TemporaryDirectory() as td:
            inp = Path(td) / "loop.json"
            inp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            proc = run_script("power_tree.py", inp)
        self.assertEqual(proc.returncode, 1)

    def test_no_sequence_order_warns_and_cumulates_delay(self):
        data = json.loads((ROOT / "assets/power_tree_example.json").read_text(encoding="utf-8"))
        for i, st in enumerate(data["stages"]):
            st.pop("sequence_order", None)
            st.pop("enable_after", None)
            st["enable_delay_ms"] = 1.0 * (i + 1)
        with tempfile.TemporaryDirectory() as td:
            inp = Path(td) / "noseq.json"
            out = Path(td) / "res.json"
            inp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            proc = run_script("power_tree.py", inp, "--json", out)
            res = load_strict_json(out)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(res["overall"], "WARN")
        cums = [r["cum_ms"] for r in res["sequencing"]]
        self.assertEqual(cums, sorted(cums))
        self.assertGreater(cums[-1], cums[0])

    def test_duplicate_output_rail_rejected(self):
        data = json.loads((ROOT / "assets/power_tree_example.json").read_text(encoding="utf-8"))
        data["stages"][1]["output"] = "1V2"  # 与 U2 输出轨重复
        with tempfile.TemporaryDirectory() as td:
            inp = Path(td) / "dup.json"
            inp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            proc = run_script("power_tree.py", inp)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("重复", proc.stderr + proc.stdout)

    def test_yaml_input(self):
        try:
            import yaml  # type: ignore
        except Exception:
            self.skipTest("PyYAML 未安装")
        data = json.loads((ROOT / "assets/power_tree_example.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            inp = Path(td) / "tree.yaml"
            inp.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
            proc = run_script("power_tree.py", inp)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PASS", proc.stdout)


class TestSmps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.mod = load_module("smps_design_mod", "smps_design.py")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _run_json(self, tag: str, *args: object):
        out = Path(self.tmp.name) / f"{tag}.json"
        proc = run_script("smps_design.py", *args, "--json", out)
        return proc, load_strict_json(out)

    def test_series_helpers(self):
        self.assertAlmostEqual(self.mod.nearest_series(9.722e-6, self.mod.E24), 10e-6, places=12)
        self.assertAlmostEqual(self.mod.nearest_series(52.5e3, self.mod.E96), 52.3e3, places=6)
        self.assertAlmostEqual(self.mod.round_up_series(9.722e-6, self.mod.E24), 10e-6, places=12)
        self.assertAlmostEqual(self.mod.round_up_series(820.1e-6, self.mod.E24), 910e-6, places=9)
        self.assertAlmostEqual(self.mod.round_up_series(910e-6, self.mod.E24), 910e-6, places=9)

    def test_buck_typical(self):
        proc, res = self._run_json(
            "buck",
            "--topology", "buck", "--vin", "12", "--vout", "5", "--iout", "2", "--fsw", "500",
            "--ripple-ratio", "0.3", "--ripple-mv", "50", "--esr-mohm", "10", "--isat", "8",
            "--step-a", "1", "--dv-tran-mv", "50", "--fc-khz", "50", "--vref", "0.8",
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(res["tool"], "smps_design")
        self.assertEqual(res["overall"], "PASS")
        r = res["result"]
        self.assertAlmostEqual(r["D"], 5 / 12, places=4)
        self.assertAlmostEqual(r["L_uh"], 10.0, places=6)  # 9.72µH → 向上取 10µH
        self.assertAlmostEqual(r["delta_i_a"], 0.5833, places=3)
        self.assertAlmostEqual(r["i_peak_a"], 2.2917, places=3)
        self.assertAlmostEqual(r["isat_req_a"], 2.979, places=2)
        self.assertAlmostEqual(r["rtop_kohm"], 52.3, places=3)
        self.assertLessEqual(r["ripple_mv"], 50.0)
        self.assertLessEqual(r["droop_mv"], 50.0)
        self.assertGreater(r["droop_mv"], 30.0)

    def test_step_without_budget_uses_reference(self):
        # 给了阶跃但未给瞬态预算：按 5%·Vout（250 mV）参考值反算输出电容，而不是只按纹波取极小的电容
        proc, res = self._run_json(
            "buck_ref", "--topology", "buck", "--vin", "12", "--vout", "5", "--iout", "2",
            "--fsw", "500", "--ripple-mv", "50", "--esr-mohm", "10", "--step-a", "1",
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(res["overall"], "PASS")
        self.assertGreaterEqual(res["result"]["cout_uf"], 10.0)
        self.assertLess(res["result"]["droop_mv"], 250.0)
        chk = next(c for c in res["checks"] if "Droop" in c["item"])
        self.assertEqual(chk["status"], "ok")
        self.assertIn("参考", chk["detail"])

    def test_buck_low_isat_fails(self):
        proc, res = self._run_json(
            "buck_fail", "--topology", "buck", "--vin", "12", "--vout", "5", "--iout", "2",
            "--fsw", "500", "--isat", "2", "--l-uh", "10",
        )
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(res["overall"], "FAIL")
        self.assertTrue(any(c["status"] == "fail" and "饱和" in c["item"] for c in res["checks"]))

    def test_invalid_numbers_rejected(self):
        proc = run_script(
            "smps_design.py", "--topology", "buck", "--vin", "12", "--vout", "5", "--iout", "2",
            "--fsw", "500", "--ripple-ratio", "0",
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("ripple_ratio", proc.stderr + proc.stdout)

    def test_buck_invalid_topology(self):
        out = Path(self.tmp.name) / "bad_buck.json"
        proc = run_script("smps_design.py", "--topology", "buck", "--vin", "12", "--vout", "13", "--iout", "1", "--json", out)
        res = load_strict_json(out)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(res["overall"], "FAIL")
        self.assertTrue(any(c["item"] == "拓扑可行性" and c["status"] == "fail" for c in res["checks"]))

    def test_boost_and_ibb(self):
        proc, res = self._run_json("boost", "--topology", "boost", "--vin", "3.7", "--vout", "12", "--iout", "1", "--fsw", "500")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertAlmostEqual(res["result"]["D"], 1 - 3.7 * 0.9 / 12, places=3)
        self.assertAlmostEqual(res["result"]["L_uh"], 5.1, places=2)
        proc2, res2 = self._run_json("ibb", "--topology", "ibb", "--vin", "5", "--vout", "5", "--iout", "1", "--fsw", "500")
        self.assertEqual(proc2.returncode, 0, proc2.stdout + proc2.stderr)
        self.assertAlmostEqual(res2["result"]["D"], (5 * 0.9) / (5 * 0.9 + 5), places=3)
        self.assertAlmostEqual(res2["result"]["v_sw_v"], 10.0, places=6)

    def test_boost_impossible_fails(self):
        proc, res = self._run_json("boost_bad", "--topology", "boost", "--vin", "12", "--vout", "5", "--iout", "1", "--fsw", "500")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(res["overall"], "FAIL")

    def test_ldo(self):
        proc, res = self._run_json("ldo", "--topology", "ldo", "--vin", "5", "--vout", "3.3", "--iout", "0.5", "--rth-ja", "60", "--ta", "40")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(res["tool"], "smps_design")
        self.assertAlmostEqual(res["result"]["ploss_w"], 0.85, places=2)
        self.assertAlmostEqual(res["result"]["tj"], 91.0, places=1)

    def test_ldo_thermal_fail(self):
        proc, res = self._run_json("ldo_fail", "--topology", "ldo", "--vin", "5", "--vout", "3.3", "--iout", "0.5", "--rth-ja", "120", "--ta", "40")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(res["overall"], "FAIL")
        self.assertTrue(any(c["item"] == "结温" and c["status"] == "fail" for c in res["checks"]))

    def test_design_json_config_and_cli_override(self):
        cfg = {
            "topology": "buck", "vin": 12, "vout": 5, "iout": 2, "fsw": 500,
            "ripple_mv": 50, "esr_mohm": 10, "isat": 8, "l_uh": 10,
        }
        path = Path(self.tmp.name) / "design.json"
        path.write_text(json.dumps(cfg), encoding="utf-8")
        out = Path(self.tmp.name) / "design_out.json"
        proc = run_script("smps_design.py", "--design", path, "--json", out)
        res = load_strict_json(out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertAlmostEqual(res["result"]["L_uh"], 10.0)
        # CLI 覆盖 JSON 中的 isat=8 → 2 应触发 FAIL
        out2 = Path(self.tmp.name) / "design_out2.json"
        proc2 = run_script("smps_design.py", "--design", path, "--isat", "2", "--json", out2)
        res2 = load_strict_json(out2)
        self.assertEqual(proc2.returncode, 1)
        self.assertEqual(res2["overall"], "FAIL")


class TestLoop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _run_json(self, tag: str, *args: object):
        out = Path(self.tmp.name) / f"{tag}.json"
        proc = run_script("loop_analysis.py", *args, "--json", out)
        return proc, load_strict_json(out)

    def test_voltage_buck_type3(self):
        proc, res = self._run_json(
            "loopv", "--mode", "voltage", "--topology", "buck", "--vin", "12", "--vout", "5", "--iout", "2",
            "--fsw", "500", "--l", "10e-6", "--cout", "47e-6", "--esr", "10e-3", "--vref", "0.8",
            "--rbot", "10e3", "--fc", "50", "--pm", "60",
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(res["tool"], "loop_analysis")
        self.assertEqual(res["overall"], "PASS")
        nom = res["nominal"]
        self.assertAlmostEqual(nom["fc"], 50e3, delta=500)
        self.assertAlmostEqual(nom["pm"], 60.0, delta=1.0)
        self.assertGreaterEqual(res["worst"]["pm"], 45.0)
        c = res["components"]
        for key in ("Ri_ohm", "Rz_ohm", "Cz_f", "Rf_ohm", "Cf_f", "Cp_f"):
            self.assertGreater(c[key], 0.0, key)
        # 角点数量 = Vin 3 × 负载 3（默认 vin 只有 1 个 → 负载 3 个）
        self.assertEqual(len(res["corners"]), 3)

    def test_voltage_buck_droop_fail(self):
        proc, res = self._run_json(
            "loopv_fail", "--mode", "voltage", "--topology", "buck", "--vin", "12", "--vout", "5", "--iout", "2",
            "--fsw", "500", "--l", "10e-6", "--cout", "47e-6", "--esr", "10e-3", "--vref", "0.8",
            "--fc", "50", "--pm", "60", "--step-a", "1", "--dv-tran-mv", "50",
        )
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(res["overall"], "FAIL")
        self.assertAlmostEqual(res["dynamic"]["droop_v"] * 1e3, 77.7, delta=3.0)
        self.assertTrue(any(c["item"] == "负载阶跃 Droop" and c["status"] == "fail" for c in res["checks"]))

    def test_droop_without_budget_uses_reference(self):
        proc, res = self._run_json(
            "loopv_ref", "--mode", "voltage", "--topology", "buck", "--vin", "12", "--vout", "5", "--iout", "2",
            "--fsw", "500", "--l", "10e-6", "--cout", "47e-6", "--esr", "10e-3", "--vref", "0.8",
            "--fc", "50", "--pm", "60", "--step-a", "1",
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(res["overall"], "PASS")
        chk = next(c for c in res["checks"] if "Droop" in c["item"])
        self.assertEqual(chk["status"], "ok")
        self.assertIn("参考", chk["detail"])

    def test_current_boost_type2(self):
        proc, res = self._run_json(
            "loopc_boost", "--mode", "current", "--topology", "boost", "--vin", "3.7", "--vout", "12", "--iout", "1",
            "--fsw", "500", "--l", "22e-6", "--cout", "100e-6", "--esr", "5e-3", "--vref", "0.8",
            "--gm-ps", "2", "--gm-ea", "300e-6", "--fc", "2", "--pm", "60",
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(res["overall"], "WARN")  # D>0.5 斜坡补偿提醒
        self.assertAlmostEqual(res["nominal"]["fc"], 2e3, delta=30)
        self.assertAlmostEqual(res["nominal"]["pm"], 60.0, delta=1.5)
        self.assertAlmostEqual(res["frhp_hz"], 8253, delta=60)
        self.assertTrue(any(c["item"] == "RHP 零点约束" and c["status"] == "ok" for c in res["checks"]))
        self.assertTrue(any(c["item"] == "斜坡补偿" and c["status"] == "warn" for c in res["checks"]))

    def test_current_buck_json_strict_with_infinity(self):
        proc, res = self._run_json(
            "loopc_buck", "--mode", "current", "--topology", "buck", "--vin", "12", "--vout", "5", "--iout", "2",
            "--fsw", "500", "--l", "10e-6", "--cout", "47e-6", "--esr", "10e-3", "--vref", "0.8",
            "--gm-ps", "4", "--gm-ea", "300e-6", "--fc", "30", "--pm", "60",
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(res["overall"], "PASS")
        self.assertIsNone(res["frhp_hz"])  # inf 被清洗为 null，JSON 仍严格合法
        self.assertAlmostEqual(res["nominal"]["pm"], 60.0, delta=1.5)

    def test_current_requires_gm_ps(self):
        proc = run_script(
            "loop_analysis.py", "--mode", "current", "--topology", "buck", "--vin", "12", "--vout", "5", "--iout", "2",
            "--fsw", "500", "--l", "10e-6", "--cout", "47e-6",
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("gm-ps", proc.stderr + proc.stdout)

    def test_invalid_voltage_relation_rejected(self):
        proc = run_script(
            "loop_analysis.py", "--mode", "voltage", "--topology", "buck", "--vin", "5", "--vout", "12", "--iout", "1",
            "--fsw", "500", "--l", "22e-6", "--cout", "100e-6",
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("vin > vout", proc.stderr + proc.stdout)

    def test_voltage_rejects_boost(self):
        proc = run_script(
            "loop_analysis.py", "--mode", "voltage", "--topology", "boost", "--vin", "3.7", "--vout", "12", "--iout", "1",
            "--fsw", "500", "--l", "22e-6", "--cout", "100e-6",
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("voltage", proc.stderr + proc.stdout)


class TestPdn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base_out = Path(cls.tmp.name) / "pdn.json"
        cls.base_proc = run_script("pdn_decoupling.py", "assets/pdn_example.json", "--json", cls.base_out)
        cls.base = load_strict_json(cls.base_out)
        cls.sug_out = Path(cls.tmp.name) / "pdn_sug.json"
        cls.sug_proc = run_script("pdn_decoupling.py", "assets/pdn_example.json", "--suggest", "--json", cls.sug_out)
        cls.sug = load_strict_json(cls.sug_out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_base_fails_with_expected_metrics(self):
        self.assertEqual(self.base_proc.returncode, 1)
        self.assertEqual(self.base["tool"], "pdn_decoupling")
        self.assertEqual(self.base["overall"], "FAIL")
        self.assertAlmostEqual(self.base["z_target_ohm"], 0.01125, places=6)
        self.assertGreater(self.base["sweep"]["z_max_ohm"], 0.01125)
        self.assertLess(self.base["sweep"]["z_max_ohm"], 0.03)
        self.assertEqual(len(self.base["capacitors"]), 4)
        self.assertGreater(self.base["step"]["v_peak_droop_mv"], 10.0)
        self.assertLess(self.base["step"]["v_peak_droop_mv"], 80.0)

    def test_suggest_improves_to_pass(self):
        self.assertEqual(self.sug_proc.returncode, 1)  # 原始配置仍为 FAIL（退出码反映输入配置）
        sg = self.sug["suggestions"]
        self.assertTrue(sg["added"])
        self.assertIsNotNone(sg["after"])
        self.assertLessEqual(sg["after"]["z_max_ohm"], self.sug["z_target_ohm"])
        self.assertEqual(sg["after"]["overall"], "PASS")
        self.assertLess(sg["after"]["v_peak_droop_mv"], self.base["step"]["v_peak_droop_mv"])

    def test_applying_suggestions_passes(self):
        cfg = json.loads((ROOT / "assets/pdn_example.json").read_text(encoding="utf-8"))
        for a in self.sug["suggestions"]["added"]:
            cfg["capacitors"].append(
                {
                    "name": a["name"],
                    "c_uf": a["c_nom_uf"],
                    "esr_mohm": a["esr_ohm"] * 1e3,
                    "esl_nh": a["l_h"] * 1e9,
                    "mount_nh": 0.0,
                    "derate_pct": a["derate_pct"],
                    "count": a["count"],
                }
            )
        with tempfile.TemporaryDirectory() as td:
            inp = Path(td) / "pdn_fixed.json"
            out = Path(td) / "pdn_fixed_out.json"
            inp.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
            proc = run_script("pdn_decoupling.py", inp, "--json", out)
            res = load_strict_json(out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(res["overall"], "PASS")

    def test_invalid_input(self):
        cfg = json.loads((ROOT / "assets/pdn_example.json").read_text(encoding="utf-8"))
        cfg["i_step"] = 0
        with tempfile.TemporaryDirectory() as td:
            inp = Path(td) / "bad.json"
            inp.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
            proc = run_script("pdn_decoupling.py", inp)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("i_step", proc.stderr + proc.stdout)


if __name__ == "__main__":
    unittest.main()
