"""解の質の比べ (切と入): python3 quality.py res.jsonl ログの置き場 スレッド数 [問題の一覧.json]
ログの new incumbent の行 (内部の最小化の値と時刻) から、最初の解・最良の解の時刻 ((秒+1) の比)、主積分 (問題ごとの最良値との相対の差 [0, 1] を
0〜min(300, 両腕の長い方の秒) で時間平均した値の差) を、サブ MIP の行から本数・解を見つけた割合・ノード数・秒・根のサブ MIP の解の値を出す。問題ごとに種で平均してから問題で平均する。"""
import gzip, json, math, re, sys
from collections import defaultdict
from ceil_ana import X
T = int(sys.argv[3]); only = set(json.load(open(sys.argv[4]))) if len(sys.argv) > 4 else None
I = re.compile(r"MIP: new incumbent (\S+) at node \d+ \(([\d.]+)s\)"); D = {}
for r in map(json.loads, open(sys.argv[1])):
    if r["threads"] != T or (only and r["problem"] not in only): continue
    inc, sub = [], []
    for l in gzip.open(f"{sys.argv[2]}/{r['tag']}_{r['problem']}_s{r['seed']}_t{T}.log.gz", "rt", errors="replace"):
        if m := I.match(l): inc.append((float(m[2]), float(m[1])))
        elif m := X.match(l): sub.append((int(m[4]), None if m[5] == "None" else float(m[5][5:-1]), float(m[6]), m[3], int(m[1])))
    D[r["problem"], r["seed"], r["tag"]] = (inc, sub, r["result"].get("time") or r["wall"])
P = sorted({(p, s) for p, s, g in D if (p, s, "off") in D and (p, s, "on") in D}); R = defaultdict(lambda: defaultdict(list))
for p in {p for p, _ in P}:
    best = min((v for (q, s, g), d in D.items() if q == p for _, v in d[0]), default=None)
    for s in [s for q, s in P if q == p]:
        a, b = D[p, s, "off"], D[p, s, "on"]
        if best is not None and a[0] and b[0]:
            H = max(1e-3, min(300, max(a[2], b[2])))
            def integ(inc):
                t, g, tot = 0.0, 1.0, 0.0; z = math.inf
                for u, v in inc:
                    u = min(max(u, t), H); tot += g * (u - t); t = u
                    if v < z: z = v; g = min(1.0, abs(v - best) / max(abs(v), abs(best), 1e-9))
                return (tot + g * (H - t)) / H
            R[p]["最初の解の時刻の比 (対数)"].append(math.log((b[0][0][0] + 1) / (a[0][0][0] + 1)))
            last = lambda inc: next(t for t, v in inc if v == min(x[1] for x in inc))
            R[p]["最良の解の時刻の比 (対数)"].append(math.log((last(b[0]) + 1) / (last(a[0]) + 1)))
            R[p]["主積分 切"].append(integ(a[0])); R[p]["主積分 入"].append(integ(b[0]))
        for n, d in (("切", a), ("入", b)):
            if d[1]:
                R[p]["サブ本数 " + n].append(len(d[1])); R[p]["サブ解あり率 " + n].append(sum(x[1] is not None for x in d[1]) / len(d[1]))
                R[p]["サブ秒/本 " + n].append(sum(x[2] for x in d[1]) / len(d[1])); R[p]["サブノード/本 " + n].append(sum(x[0] for x in d[1]) / len(d[1]))
                R[p]["サブ時間切れ率 " + n].append(sum(x[3] == "TimeLimit" for x in d[1]) / len(d[1]))
        # 始めの 1 本 (ここまでは親の道筋が同じなので、同じサブ MIP どうしの比べになる): 自由列の数が同じときだけ
        if a[1] and b[1] and a[1][0][4] == b[1][0][4]:
            u, v = a[1][0], b[1][0]
            R[p]["始めの 1 本の秒の比 (対数)"].append(math.log((v[2] + .1) / (u[2] + .1)))
            w = lambda x: math.inf if x[1] is None else x[1]
            R[p]["始めの 1 本: 入の解が良い +1 / 悪い -1"].append(0 if w(u) == w(v) or abs(w(u) - w(v)) <= 1e-9 * abs(w(u)) else (1 if w(v) < w(u) else -1))
K = sorted({k for d in R.values() for k in d}); mean = lambda v: sum(v) / len(v)
print(f"{T}T、{len(P)} 組\n\n| 量 | 平均 (対数の比は戻した値) | 問題の数 |\n|---|---|---|")
for k in K:
    v = [mean(d[k]) for d in R.values() if k in d]; m = mean(v)
    print(f"| {k.replace(' (対数)', '')} | {math.exp(m) if '対数' in k else m:.4g} | {len(v)} |")
