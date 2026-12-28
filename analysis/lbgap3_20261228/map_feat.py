"""地図の得と害の分かれ目の量 (既定のログから): 根の LP → 木の始まりの下界の伸び (根の伸び)、木の始まり → 60 秒の下界の伸び (木の伸び)、
その比、木の秒、組の再スタートの回数。res_map.jsonl と removeC_20261224/logs/lbm*_1T_*。"""
import gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "removeC_20261224" / "logs"
R = {(r["tag"], r["problem"]): r for r in map(json.loads, open(D / "res_map.jsonl"))}
def feat(tag, p):
    x = gzip.open(L / f"{tag}_{p}_s1.log.gz", "rt").read()
    ts = re.findall(r"TRSTAT: tree start outer (\S+) solve \S+ restarts (\d+) lb (\S+)", x)
    lp = re.search(r"MIP: root LP (\S+) \(", x)
    return ts, float(lp.group(1)) if lp else None, x.count("SHRINK root end: restart ")
print("| 問題 | 既定の状態 | 根 LP | 木の始まりの下界 (秒) | 60 秒の下界 | 木の伸び/根の伸び | 組の木の始まりの数 | 組の 60 秒の下界 |"); print("|---|---|---|---|---|---|---|---|")
for (t, p), a in R.items():
    if t != "lbmdef_1T": continue
    b = R[("lbmcmb_1T", p)]; s = a["result"]
    ts, lp, _ = feat(t, p); tb, _, _ = feat("lbmcmb_1T", p)
    if not ts or lp is None: continue
    t0, lb0 = float(ts[0][0]), float(ts[0][2]); fin = s["bound"] if s["status"] != "optimal" else s["objective"]
    rg = lb0 - lp; tg = (fin - lb0) if fin is not None else float("nan")
    r = tg / rg if abs(rg) > 1e-9 else float("inf")
    print(f"| {p} | {s['status'][:3]} {s['time']:.0f} | {lp:.6g} | {lb0:.6g} ({t0:.0f}) | {fin!s:.8} | {r:.3g} | {len(tb)} | {b['result']['bound']!s:.8} |")
