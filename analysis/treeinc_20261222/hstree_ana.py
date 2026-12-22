#!/usr/bin/env python3
"""HSTREE 試作 (§11) の 4 腕 h0・hs・ax・hsnw の集計。

res_arm_s{5,6,7}_*.jsonl と logs/arm/<p>_s<seed>_<arm>.log.gz を読み、(問題, 種, 腕) ごとに
終わった状態と秒・返した値・最後に暫定解が良くなった秒 (MIP-INC の最後の行)・
ALNS-CP の腕ごとの回数/改善/仕事 (最後の "ALNS-CP arms" 行)・HSTREE の回数・改善・dtick の和 を出す。

  python3 hstree_ana.py   → hstree.md を書く
"""
import glob, gzip, json, re
from pathlib import Path

D = Path(__file__).resolve().parent
INC = re.compile(r"^MIP-INC ([0-9.]+) (\S+)")
ARMS = re.compile(r"^ALNS-CP arms \(calls/improved/work\): (.*)")
HS = re.compile(r"HSTREE (RINS|RENS) .* improved (true|false) .* dtick ([0-9.]+)")
ORDER = ["h0", "hs", "ax", "hsnw"]

rows = []
for f in sorted(glob.glob(str(D / "res_arm_s[567]_*.jsonl"))):
    for l in open(f):
        r = json.loads(l)
        p, s, a = r["problem"], r["seed"], r["arm"]
        lines = gzip.open(D / "logs" / "arm" / f"{p}_s{s}_{a}.log.gz", "rt", errors="replace").read().splitlines()
        inc = [float(m[1]) for m in map(INC.match, lines) if m]
        arms = [m[1] for m in map(ARMS.match, lines) if m]
        work = {}
        if arms:
            for part in arms[-1].split(", "):
                n, v = part.split(" ")
                c, i, w = v.split("/")
                work[n] = (int(c), int(i), float(w))
        hs = [m.groups() for m in map(HS.search, lines) if m]
        res = r["result"]
        rows.append(dict(p=p, s=s, a=a, st=res["status"], t=res.get("time", res.get("seconds")),
                         obj=res["objective"], last=inc[-1] if inc else None, work=work,
                         hsn=len(hs), hsimp=sum(x[1] == "true" for x in hs), hsd=sum(float(x[2]) for x in hs),
                         hsrens=sum(x[0] == "RENS" for x in hs), src=r["src"], host=r["host"]))

out = ["# HSTREE 4 腕 (h0・hs・ax・hsnw) の集計 (hstree_ana.py が書く)", "",
       "値は返した値 (sct2・nexp は最小化形でない元の向き)。最後 = 最後に暫定解が良くなった秒。",
       "ALNS 仕事 = ALNS-CP の腕ごとの work (tick 秒) の和、うち hsrins。HSTREE = 回数 (うち RENS) / 改善 / dtick 和。", "",
       "| 問題 | 種 | 腕 | 状態 | 秒 | 値 | 最後 | ALNS 回数 | ALNS 仕事 | うち hsrins | HSTREE | 版 | 台 |",
       "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
key = lambda x: (x["p"], x["s"], ORDER.index(x["a"]) if x["a"] in ORDER else 9)
for x in sorted(rows, key=key):
    w = x["work"]
    calls = sum(v[0] for k, v in w.items() if k != "hsrins")
    tot = sum(v[2] for v in w.values())
    hw = w.get("hsrins", (0, 0, 0.0))[2]
    t = f"{x['t']:.0f}" if isinstance(x["t"], (int, float)) else "-"
    obj = "-" if x["obj"] is None else f"{x["obj"]:.7g}"
    last = "-" if x["last"] is None else f"{x['last']:.0f}"
    out.append(f"| {x['p']} | {x['s']} | {x['a']} | {x['st']} | {t} | {obj} | {last} | {calls} | {tot:.1f} | {hw:.1f} | "
               f"{x['hsn']} ({x['hsrens']}) / {x['hsimp']} / {x['hsd']:.1f} | {x['src']} | {x['host']} |")
(D / "hstree.md").write_text("\n".join(out) + "\n")
print("\n".join(out))
