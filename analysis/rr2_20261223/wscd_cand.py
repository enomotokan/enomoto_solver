# 診断 ENOMOTO_MIP_DIAG_CAND の行 (FKBv の diag_cand.patch) から、WS の各判定で W (w の下限) と S (整数列の割合) のどちらが判断を変えたかを数える (JCST)
import json, gzip, re, os, sys
from collections import Counter, defaultdict
D = os.path.dirname(os.path.abspath(__file__))
base = {}
for l in open(os.path.join(D, "res_wsc_JCST.jsonl")):
    r = json.loads(l)
    if r["tag"].startswith("wsc_WS"): base[(r["problem"], r["seed"], r["threads"])] = r["result"]
print("| 問題 | T | 種 | 判定 (根 k: 場所 ws/base) | W だけ / S だけで | 診断なしとノード数 |\n|---|---|---|---|---|---|")
tot = Counter()
for l in open(os.path.join(D, "res_wscd_JCST.jsonl")):
    r = json.loads(l); p, s, t = r["problem"], r["seed"], r["threads"]
    f = os.path.join(D, "logs", f"{r['tag']}_{p}_s{s}_ours.log.gz")
    items, why = [], []
    for x in gzip.open(f, "rt", errors="replace"):
        m = re.match(r"CAND w (.+?): restarts (\d+) base (\w+) ws (\w+).*\(w ([\d.]+)/([\d.]+), s ([\d.]+)/([\d.]+), c ([\d.]+)\)", x)
        if not m: continue
        tag, k, b, wsv = m[1], int(m[2]), m[3] == "true", m[4] == "true"
        w0, ww, s0, si, c = map(float, m.group(5, 6, 7, 8, 9))
        g = lambda w, s: s > 0 and w > 0 and w * s >= c
        oW, oS = g(ww, s0), g(w0, si)
        items.append(f"{k}:{ {'heur resume check':'h','end':'e','cut round':'c'}.get(tag, tag)} {'T' if wsv else 'f'}/{'T' if b else 'f'}")
        if wsv != b:
            why.append("W" * oW + "S" * oS or "両方")
            tot[(p, t, "W" * oW + "S" * oS or "両方")] += 1
    bn = base.get((p, s, t)); same = bn and bn["nodes"] == r["result"]["nodes"]
    print(f"| {p} | {t} | {s} | {' '.join(items)} | {', '.join(why) or '—'} | {'同じ' if same else ('違う (%s → %s)' % (bn['nodes'] if bn else '—', r['result']['nodes']))} |")
print("\n判断が分かれた判定 (WS ≠ base) の数 (W だけで変わる = W、S だけで = S、どちらでも = WS、両方そろって初めて = 両方):\n")
for k, v in sorted(tot.items()): print(f"- {k[0]} {k[1]}T {k[2]}: {v}")
