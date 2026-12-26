"""复核应用资料中的数值、极端工况，以及资料检索的可追溯性。"""
import json
import math
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cases
import loop_analysis as loop
import pdn_decoupling as pdn
import power_tree as tree
import smps_design as stage


def asset(name):
    return json.loads((ROOT / "assets" / (name + ".json")).read_text(encoding="utf8"))


class Benchmarks(unittest.TestCase):
    def test_slva721a_table_3(self):
        d = stage.calculate(asset("bd09_ibb"))
        r = d["result"]
        self.assertAlmostEqual(r["D"], 0.795, delta=0.001)
        self.assertAlmostEqual(r["il_avg_a"], 0.488, delta=0.001)
        self.assertAlmostEqual(r["i_peak_a"], 0.671, delta=0.001)
        self.assertAlmostEqual(d["recommendations"]["cout_req_uf"], 9.6, delta=0.05)

    def test_tps54360b_p24(self):
        d = stage.calculate(asset("bd01_buck"))
        r = d["corners"][-1]
        self.assertEqual(r["vin"], 60)
        self.assertAlmostEqual(r["delta_i_a"], 0.932, delta=0.001)
        self.assertAlmostEqual(r["i_peak_a"], 3.97, delta=0.005)
        self.assertEqual(d["recommendations"]["v_sw"], 60)
        self.assertTrue(d["assumptions"]["cout_placeholder"])

    def test_pulse_current_and_esr(self):
        for topo in ("boost", "ibb"):
            d = stage.calculate(dict(topology=topo, vin=3, vout=9, iout=1, l_uh=10, eff=.9, esr_mohm=20))
            r = d["result"]
            self.assertAlmostEqual(r["il_avg_a"] * (1-r["D"]), 1)
            self.assertAlmostEqual(r["ripple_esr_mv"], 20*r["i_peak_a"])
            self.assertAlmostEqual(r["cout_rms_a"] ** 2, r["i_rect_rms_a"] ** 2 - 1)

    def test_boost_high_input_cannot_hide_behind_efficiency(self):
        d = stage.calculate(dict(topology="boost", vin=3.6, vin_max=5.1, vout=5, eff=.85, iout=1))
        self.assertEqual(d["overall"], "FAIL")
        self.assertFalse(d["recommendations"])

    def test_async_buck_volt_seconds(self):
        r = stage.calculate(dict(topology="buck", vin=10, vout=5, diode_vf=.5, iout=2,
                                 fsw=500, l_uh=10))["result"]
        self.assertAlmostEqual(r["delta_i_a"], 5.5*(1-r["D"])/5)

    def test_voltage_corners_same_parts(self):
        d = stage.calculate(dict(topology="buck", vin=12, vin_min=9, vin_max=24, vout=5,
                                 iout=2, ton_min_ns=500, fsw=500, ripple_mv=30))
        self.assertEqual(d["overall"], "FAIL")
        self.assertEqual(len({r["L_uh"] for r in d["corners"]}), 1)
        self.assertEqual(len({r["cout_uf"] for r in d["corners"]}), 1)
        self.assertEqual([c["vin"] for c in d["corners"] if c["ton_ns"] < 500], [24])

    def test_transient_budget(self):
        for cap, fc, expected in [(47,50,77.73), (100,50,41.83), (100,26,71.21), (180,26,44.01)]:
            r = stage.calculate(dict(asset("buck_step"), cout_uf=cap, fc_khz=fc))
            self.assertAlmostEqual(r["result"]["droop_mv"], expected, delta=.01)
            self.assertEqual(r["overall"] == "FAIL", expected > 50)
            self.assertTrue(all((c["status"] == "fail") == (expected > 50)
                                for c in r["checks"] if c["item"] == "输出电容需求(瞬态)"))

    def test_hard_budget_and_limits(self):
        self.assertEqual(stage.calculate(dict(asset("buck_step"), dv_tran_mv=76))["overall"], "FAIL")
        for args in (dict(ilim_min=3.4), dict(isat=5, ilim_max=6), dict(ripple_mv=13)):
            self.assertEqual(stage.calculate(dict(asset("buck_step"), dv_tran_mv=100, **args))["overall"], "FAIL")

    def test_ldo_hot_and_cold(self):
        r = stage.calculate(asset("bd11_ldo"))["result"]
        self.assertAlmostEqual(r["ploss_w"], .160036)
        self.assertAlmostEqual(r["headroom_mv"], 300)
        self.assertAlmostEqual(r["tj"], 101.0036)
        self.assertAlmostEqual(r["efficiency"], .56/(3.3*.20001))
        self.assertAlmostEqual(r["iout_max_thermal"], (.4-3.6e-5)/.8)

    def test_invalid_design(self):
        for args in (dict(eff=1.01), dict(eff=0), dict(esr_mohm=-1), dict(cout_uf=0),
                     dict(vin_min=25), dict(vout=math.nan), dict(fsw=math.inf), dict(c_out=22)):
            with self.assertRaises(SystemExit):
                stage.calculate(dict(asset("buck_step"), **args))


class SystemChecks(unittest.TestCase):
    def test_ldo_input_current(self):
        cfg = asset("power_tree_example")
        a = tree.analyze(cfg)
        self.assertAlmostEqual(a["stages"][2]["iin_peak"], .18003)
        self.assertAlmostEqual(a["stages"][0]["iin_peak"], 1.2*3.2/(.88*4.75)+.00005)
        self.assertAlmostEqual(a["total_input_power_w"]-a["terminal_load_power_w"],
                               sum(s["ploss"] for s in a["stages"]))

    def test_bad_rail_or_efficiency(self):
        for args in (dict(efficiency=1.1), dict(output="U1"), dict(efficiency=0)):
            cfg = asset("power_tree_example")
            cfg["stages"][0].update(args)
            with self.assertRaises(SystemExit):
                tree.analyze(cfg)

    def test_missing_order_dependency(self):
        cfg = asset("power_tree_example")
        for s in cfg["stages"]:
            s.pop("sequence_order")
        self.assertEqual([r["id"] for r in tree.analyze(cfg)["sequencing"]], ["U2", "U1", "U3"])
        cfg["stages"][0]["enable_after"] = ["U3"]
        self.assertEqual(tree.analyze(cfg)["overall"], "FAIL")

    def test_equal_order_is_not_a_dependency(self):
        cfg = asset("power_tree_example")
        cfg["stages"][2]["sequence_order"] = 2
        self.assertEqual(tree.analyze(cfg)["overall"], "FAIL")

    def test_type3_independent_gain_at_target(self):
        r = loop.voltage_mode_buck(dict(vin=12, vout=5, iout=2, fsw=500, l=10e-6, cout=47e-6, esr=.01))
        c = r["components"]
        s = 2j*math.pi*50000
        zin = 1/(1/c["Ri_ohm"] + 1/(c["Rz_ohm"] + 1/(s*c["Cz_f"])))
        zf = 1/(s*c["Cp_f"] + 1/(c["Rf_ohm"] + 1/(s*c["Cf_f"])))
        zpar = 1/(1/2.5 + 1/(.01 + 1/(s*47e-6)))
        self.assertAlmostEqual(abs(12*zpar/(s*10e-6+zpar)*zf/zin), 1)

    def test_crossings(self):
        d = loop.analyze_bode([1,10,100,1000], [10,-10,5,-5], [-120,-150,-170,-190])
        self.assertEqual(d["crossings"], 3)
        self.assertAlmostEqual(d["pm"], 0)
        self.assertAlmostEqual(d["fc_high"], math.sqrt(1e5))
        self.assertAlmostEqual(d["gm"], 0)

    def test_no_hidden_invalid_corner(self):
        proc = subprocess.run([sys.executable, str(ROOT/"scripts/loop_analysis.py"), "--vin","12",
                               "--vin-min","4","--vout","5","--iout","2","--fsw","500",
                               "--l","1e-5","--cout","47e-6"], capture_output=True)
        self.assertNotEqual(proc.returncode, 0)

    def test_pdn_pure_resistor_and_inductor(self):
        # 正向 ΔI=2 A，R=10 mΩ。L=10 nH 时电压还应含近似 L·di/dt 项。
        def step(L, rise):
            return pdn.step_response([], .01, L, 2, span_us=100, n=8192, rise_ns=rise)
        r = step(0, 200)
        self.assertAlmostEqual(r["v_peak_droop_mv"], 20)
        self.assertAlmostEqual(r["v_overshoot_mv"], 0)
        self.assertGreater(step(1e-8, 200)["v_peak_droop_mv"], step(1e-8, 2000)["v_peak_droop_mv"])

    def test_suggestion_roundtrip(self):
        cfg = asset("pdn_example")
        before = pdn.analyze(cfg, True)
        replay = before["suggestions"]["replay_config"]
        after = pdn.analyze(replay)
        self.assertEqual(cfg, asset("pdn_example"))
        self.assertEqual(before["checks"], pdn.analyze(cfg)["checks"])
        self.assertAlmostEqual(after["sweep"]["z_max_ohm"], before["suggestions"]["after"]["z_max_ohm"])
        self.assertAlmostEqual(after["step"]["v_peak_droop_mv"], before["suggestions"]["after"]["v_peak_droop_mv"])
        used = sum(a["count"] for a in before["suggestions"]["added"])
        self.assertEqual(sum(c["max_add"] for c in cfg["candidates"]) - used,
                         sum(c["max_add"] for c in replay["candidates"]))

    def test_export_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "user.json"
            p.write_text("keep", encoding="utf8")
            result = subprocess.run([sys.executable, str(ROOT / "scripts/pdn_decoupling.py"),
                                     str(ROOT/"assets/pdn_example.json"), "--save-suggested", str(p)],
                                    capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(p.read_text(encoding="utf8"), "keep")

    def test_pdn_invalid_capacitor(self):
        for k,v in (("derate_pct",100),("count",1.2),("esl_nh",-1),("esr_mohm",-5)):
            with self.assertRaises(SystemExit):
                pdn.prep_caps([dict({"c_uf":1}, **{k:v})])

    def test_pdn_invalid_band(self):
        with self.assertRaises(SystemExit):
            pdn.analyze(dict(asset("pdn_example"), eval_band_hz=[1e10,1e11]))


class ReferenceCases(unittest.TestCase):
    def test_catalog(self):
        rows = cases.catalog()
        self.assertEqual(len(rows), len({r["id"] for r in rows}))
        self.assertGreaterEqual(len(rows), 59)
        for r in rows:
            self.assertTrue(r["links"] and r["evidence"] and r["review"])
            if r["source"] == "github":
                ids = set()
                for ref in r["links"]:
                    m = re.search(r"/(?:blob|tree)/([0-9a-f]{40})(?:/|$)", ref["url"])
                    self.assertIsNotNone(m, ref["url"])
                    ids.add(m[1])
                self.assertEqual(len(ids), 1)
            if r["preset"]:
                cfg = json.loads((ROOT/r["preset"]).read_text(encoding="utf8"))
                self.assertTrue(stage.calculate(cfg)["result"])

    def test_search(self):
        self.assertEqual(cases.search("BD09")[0]["id"], "BD09")
        self.assertIn("GH03", [r["id"] for r in cases.search("升降压", "github")])
        self.assertIn("GH15", [r["id"] for r in cases.search("USB PD", "github")])
        self.assertNotIn("GH08", [r["id"] for r in cases.search("USB PD", "github")])
        self.assertIn("BD01", [r["id"] for r in cases.search(vin=24, vout=5)])
        self.assertEqual(cases.search(vin=24, vout=-12)[0]["id"], "BD10")

    def test_export_from_another_folder(self):
        with tempfile.TemporaryDirectory() as d:
            for word,n in (("GH11",1), ("xyz_no_such_abc",0)):
                proc = subprocess.run([sys.executable, str(ROOT/"scripts/cases.py"), word,
                                       "--json","out/res.json"],cwd=d,capture_output=True)
                self.assertEqual(proc.returncode, 0)
                r = json.loads((Path(d)/"out/res.json").read_text(encoding="utf8"))
                self.assertEqual(r["count"], n)
                self.assertEqual(r["overall"], "PASS" if n else "WARN")
