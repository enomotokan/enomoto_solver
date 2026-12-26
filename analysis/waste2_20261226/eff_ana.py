"""eff.py のログの比べ: 時刻と秒を消すと同じになる行 (前後とも 1 回だけ出る行) のうち、終わりの始末 (finish start) より前で時刻のついた最後の行を「同じところまで進んだ」印とし、
そこまでの秒を前後で比べる。python3 eff_ana.py → 標準出力 (ana_eff.md に写す)。$PERFDIR のログを読む。"""
import collections, gzip, json, os, re
PD = os.environ.get("PERFDIR", "/home/user/perf_w2")
R = collections.defaultdict(dict)
for r in map(json.loads, open("res_eff.jsonl")): R[r["problem"]][r["arm"]] = r
SEC = re.compile(r"\d+(?:\.\d+)?(?:e-?\d+)? ?(?:ms|us|s)\b")
AT = re.compile(r"(?:\bat |\()(\d+\.\d+)s\b")
def load(p, a):
    d = {}; n = collections.Counter()
    PROG = re.compile(r"^MIP: +(\d+(?:\.\d+)?)s nodes")
    for l in gzip.open(f"{PD}/eff_{p}_{a}.log.gz", "rt"):
        if "finish start" in l: break
        k = re.sub(r"secs \S+", "secs #", SEC.sub("#", l.strip())); n[k] += 1
        g = PROG.match(l)
        if g: d[k] = (float(g[1]), l.strip()); continue
        m = AT.findall(l)
        if m: d[k] = (max(map(float, m)), l.strip())
    return {k: v for k, v in d.items() if n[k] == 1}
print("| 問題 | ノード 前 → 後 | 目的値 前 / 後 | 下界 前 / 後 | 同じ行に着いた秒 前 → 後 | 比 | 着いた行 |\n|---|---|---|---|---|---|---|")
for p, d in R.items():
    if len(d) < 2: continue
    b, a = d["before"], d["after"]
    if b["status"] == a["status"] == "optimal": t = (b["time"], a["time"], "終わり")
    else:
        x, y = load(p, "before"), load(p, "after")
        c = [k for k in x if k in y and x[k][0] < 249.5 and y[k][0] < 249.5]
        k = max(c, key=lambda k: x[k][0]) if c else None
        t = (x[k][0], y[k][0], k[:90].replace("|", "/")) if k else (float("nan"), float("nan"), "なし")
    print(f"| {p} | {b['nodes']} → {a['nodes']} | {b['objective']} / {a['objective']} | {b['bound']} / {a['bound']} | {t[0]:.1f} → {t[1]:.1f} | {t[1]/t[0]:.3f} | {t[2]} |")
