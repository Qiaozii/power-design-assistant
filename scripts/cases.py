#!/usr/bin/env python3
"""按案例编号、器件、拓扑或场景检索本地资料。仅用 Python 标准库。"""
from __future__ import annotations

import argparse
import math
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = {"board": "board-designs.md", "github": "github-hardware.md", "industry": "industry.md"}
GROUPS = [
    ("降压", "buck", "stepdown"), ("升压", "boost", "stepup"),
    ("升降压", "buckboost", "跨压", "四开关"), ("反相", "负压", "ibb", "负电源"),
    ("ldo", "线性稳压", "低压差"), ("充电", "charger"), ("flyback", "反激"),
    ("usbpd", "pd", "usbcpd", "pdo", "诱骗", "epr"), ("usbc", "typec"),
    ("光伏", "太阳能", "mppt"), ("efuse", "电子保险丝", "电子熔丝"),
    ("电源树", "多轨", "时序"), ("电源路径", "双路", "切换", "防倒灌", "冗余"),
    ("环路", "补偿", "fra", "相位裕度"), ("去耦", "pdn", "电源完整性"),
    ("锂电", "电芯", "锂离子", "lipo", "liion"), ("车载", "汽车", "抛负载"),
    ("恒流", "恒压", "cccv", "台式电源", "实验室电源"), ("噪声", "低噪", "psrr"),
    ("隔离", "isolated"), ("多相", "双相", "两相", "交错"), ("发热", "温升", "热调节"),
    ("fpga", "zynq"), ("1s", "单节", "一串"), ("2s", "两串", "双节"),
]
ALIASES = {term: group for group in GROUPS for term in group}
LINK = re.compile(r"\[([^\]]+)\]\((https://[^\s]+?)\)(?=\s|$)")
HEADER = re.compile(r"^### ([A-Z]{2}\d{2}) (.+)$", re.M)


def normalize(s: str) -> str:
    return re.sub(r"[\s/_·−–—-]", "", unicodedata.normalize("NFKC", s).lower())


# 仅登记原文明确的直流输入点/区间和固定输出，不能由范围推断带载能力。
# 三列为输入下限、上限、输出，可有多个明确的固定输出档。
DC = {
    "BD01": (8.5, 60, [5]), "BD02": (8.5, 60, [5]), "BD03": (3.7, 17, [3.3]),
    "BD04": (15, 100, [12]), "BD05": (12, 12, [5]), "BD06": (3, 5, [9]),
    "BD07": (2.6, 5, [3.3]), "BD08": (2, 16, [3.3, 5]), "BD09": (2.7, 5.5, [-10]),
    "BD10": (24, 24, [-12]), "BD11": (3.1, 3.6, [2.8]), "BD12": (3.3, 4.2, [-3, 3]),
    "GH01": (12, 12, [3.3]), "GH04": (3.7, 3.7, [5.2]), "GH13": (24, 24, [12]),
    "GH19": (1.8, 5.5, [3.3]), "IN05": (40, 57, [24]), "IN07": (9, 18, [24]),
    "IN18": (380, 420, [60]),
}


def catalog() -> list[dict]:
    result = []
    ids = set()
    presets = {p.stem[:4].upper(): p.relative_to(ROOT).as_posix()
               for p in (ROOT / "assets").glob("bd??_*.json")}
    for source, filename in DOCS.items():
        path = ROOT / "references" / filename
        text = path.read_text(encoding="utf-8-sig")
        headers = list(HEADER.finditer(text))
        for i, match in enumerate(headers):
            code, title = match.groups()
            stop = headers[i + 1].start() if i + 1 < len(headers) else len(text)
            lines = [line[2:] for line in text[match.end():stop].splitlines() if line.startswith("- ")]
            if code in ids or len(lines) != 3:
                raise ValueError(f"请核对 {filename} 中的 {code}，编号需唯一，正文应有依据、迁移和原文三项")
            evidence, review, refs = [re.sub(r"^(?:\*\*[^*]+\*\*\s*|[^｜]+｜)", "", line) for line in lines]
            links = [dict(label=t, url=u) for t, u in LINK.findall(refs)]
            if not links:
                raise ValueError(f"{code} 缺少原文链接")
            ids.add(code)
            result.append(dict(id=code, title=title, source=source, evidence=evidence, review=review,
                               links=links, dc=DC.get(code), preset=presets.get(code), file="references/" + filename))
    return result


def search(query: str = "", source: str = "all", vin=None, vout=None) -> list[dict]:
    query = re.sub(r"(?i)(\d)\s+(?=(?:v|a|w|ma|mv|vac|vdc)\b)", r"\1", query)
    query = re.sub(r"(?i)\busb[- ]?c?\s+pd\b", "usbpd", query)
    terms = [normalize(x) for x in query.split() if normalize(x)]
    matches = []
    for row in catalog():
        if source != "all" and row["source"] != source:
            continue
        if vin is not None or vout is not None:
            if not row["dc"]:
                continue
            lo, hi, outputs = row["dc"]
            if vin is not None and not lo <= vin <= hi:
                continue
            if vout is not None and vout not in outputs:
                continue
        title = normalize(row["title"])
        text = normalize(" ".join([row["evidence"], row["review"], *[a["label"] for a in row["links"]]]))
        score = 0
        for term in terms:
            if re.fullmatch("(?:gh|bd|in)[0-9]{2}", term):
                if term != row["id"].lower():
                    break
                score += 100
                continue
            words = ALIASES.get(term, (term,))
            def hits(value):
                if term in ("buck", "降压", "stepdown", "boost", "升压", "stepup"):
                    value = value.replace("buckboost", "").replace("升降压", "")
                if term in ("ibb", "反相", "负压", "负电源"):
                    value = value.replace("非反相", "")
                if term in ("pd", "usbpd", "usbcpd"):
                    return any(w in value for w in ("usbpd", "usbcpd", "pdo", "诱骗", "pd受电", "pdepr"))
                return any(w in value for w in words)
            if hits(title):
                score += 10 + (term in title)
            elif hits(text):
                score += 1
            else:
                break
        else:
            matches.append((score, row))
    return [v for _, v in sorted(matches, key=lambda item: -item[0])]


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("keywords", nargs="*", help="多个词为空格分隔的交集，如 24V 降压，或直接输入 BD09")
    parser.add_argument("--vin", type=float, help="仅检索有直流输入点或区间标注的案例，单位 V")
    parser.add_argument("--vout", type=float, help="仅检索有固定输出标注的案例，负轨带负号，单位 V")
    parser.add_argument("--source", choices=["all", *DOCS], default="all")
    parser.add_argument("--detail", action="store_true", help="展开证据、复核建议和链接")
    parser.add_argument("--json", metavar="FILE", help="导出检索结果，含原文链接、样例路径")
    args = parser.parse_args()
    query = " ".join(args.keywords)
    if any(x is not None and not math.isfinite(x) for x in (args.vin, args.vout)):
        parser.error("电压必须是有限数值")
    rows = search(query, args.source, args.vin, args.vout)
    if args.vin is not None or args.vout is not None:
        print(f"限 {len(DC)} 个已标注直流工况，只筛电压，未核查电流、压差或温升。")
    detail = args.detail or len(rows) == 1
    print(f"匹配 {len(rows)} 条。关键词仅供检索，须核对电压方向、工况和版本。")
    for r in rows:
        print(f"{r['id']}  {r['title']}")
        if detail:
            print("  " + r["evidence"] + "\n  " + r["review"])
            for a in r["links"]:
                print(f"  {a['label']}  {a['url']}")
            if r["preset"]:
                print("  python scripts/smps_design.py --design " + r["preset"])
    if not rows:
        print("未收录该组合，可减少关键词或查原厂资料。")
    if args.json:
        path = Path(args.json)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = dict(tool="cases", schema_version="1.0", query=query, source=args.source, vin=args.vin, vout=args.vout, count=len(rows),
                    results=rows, overall="PASS" if rows else "WARN",
                    checks=[dict(status="ok" if rows else "warn", item="检索", detail=f"命中 {len(rows)} 条")])
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
