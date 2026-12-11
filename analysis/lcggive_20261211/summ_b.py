"""LCGGIVE B の集計: python analysis/lcggive_20261211/summ_b.py [組 ...]  (既定 lp4 p58_1 p58_4)
g/def の (秒 + 1) の幾何平均の比 (問題ごとに種を平均してから)、解けた数、最適値の食い違い、TREEGIVE の数え (候補・Global・LCG が受け取った・入れた) を出す。"""
import json, math, re, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
for st in (sys.argv[1:] or ["lp4", "p58_1", "p58_4"]):
    f = D / f"res_b_{st}.jsonl"
    if not f.exists(): continue
    R = [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
    t = defaultdict(lambda: defaultdict(list)); solved = defaultdict(int); opt = defaultdict(set); crash = 0
    tg = [0, 0, 0, 0]; chk = 0.0; nz = set()
    for r in R:
        res = r["result"]; s = res.get("status")
        if s not in ("optimal", "infeasible", "time_limit"): crash += 1
        if s in ("optimal", "infeasible"): solved[r["arm"]] += 1
        if s == "optimal": opt[r["problem"]].add(round(res["objective"], 6))
        t[r["problem"]][r["arm"]].append(res["time"] if s in ("optimal", "infeasible") else r["tl"])
        if r["arm"] != "g": continue
        for l in res.get("lines", []):
            m = re.match(r"MIP: TREEGIVE tree: candidates (\d+) global (\d+) check ([\d.]+)s; 1T LCG: received (\d+) added (\d+)", l)
            if m:
                tg[0] += int(m[1]); tg[1] += int(m[2]); chk += float(m[3])
                if r["threads"] == 1: tg[2] += int(m[4]); tg[3] += int(m[5])
                if int(m[2]) > 0: nz.add(r["problem"])
            m = re.match(r'LCGTREEGIVE: \{"recv": (\d+), "added": (\d+)', l)
            if m and r["threads"] > 1: tg[2] += int(m[1]); tg[3] += int(m[2])
    rs = sorted((math.exp(sum(math.log(x + 1) for x in v["g"]) / len(v["g"]) - sum(math.log(x + 1) for x in v["def"]) / len(v["def"])), p) for p, v in t.items() if v["g"] and v["def"])
    g = math.exp(sum(math.log(x) for x, _ in rs) / len(rs))
    rsn = [x for x, p in rs if p in nz]
    gn = math.exp(sum(math.log(x) for x in rsn) / len(rsn)) if rsn else float("nan")
    bad = [p for p, v in opt.items() if len(v) > 1]
    print(f"## {st}: {len(R)} 行、crash {crash}、最適値の食い違い {bad or 'なし'}")
    print(f"  g/def {g:.3f} ({len(rs)} 問)、Global の対が 1 本以上あった {len(rsn)} 問だけでは {gn:.3f}。解けた def {solved['def']} g {solved['g']}")
    print("  遅い側: " + ", ".join(f"{p} {x:.2f}" for x, p in rs[::-1][:4]) + " | 速い側: " + ", ".join(f"{p} {x:.2f}" for x, p in rs[:4]))
    print(f"  TREEGIVE: 候補 {tg[0]}、Global {tg[1]}、LCG が受け取った {tg[2]}、入れた {tg[3]}、確かめの秒 {chk:.3f}")
