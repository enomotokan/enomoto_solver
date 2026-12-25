# 種 2・3 の表: 既定 (def) と形 1 (alt1a) を同じ種で比べる。使い方: python3 tab_d.py <結果.jsonl>...
# 縮み % = (形 1 の下界 − 既定の下界) ÷ (最適値 − 既定の下界)。良・悪の境は 1% (解は相対 1e-6)。
# 版 v12 は時間切れの報告から床 (照合済み) が落ちていたので、環境変数 LOGS があれば、形 1 の下界をログの床の最大で補う
# (最小化の問題だけ。暫定解の値で抑える)。
import gzip, json, os, re, sys
logs = os.environ.get("LOGS")
def floor(p, s):
    fs = [float(x) for x in re.findall(r"ALTROOT turn .*? floor (-?[0-9.e+-]+)", gzip.open(f"{logs}/alt1a_{p}_s{s}_t1.log.gz", "rt").read())]
    return max(fs, default=float("-inf"))
root = os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])), "..", "..")
opt = {}
for l in open(os.path.join(root, "analysis/coll2017_20261219/raw/miplib2017-v38.solu")):
    p = l.split()
    if len(p) >= 3 and p[0] in ("=opt=", "=best="):
        opt[p[1]] = float(p[2])
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        if r["tag"] in ("def", "alt1a"):
            R[r["problem"], r["seed"], r["tag"]] = r["result"]
SH = {}
cnt = {"下界": [0, 0, 0], "解": [0, 0, 0]}
print("| 問題 | 種 | 下界 既定 | 下界 形 1 | 縮み % | 解 既定 | 解 形 1 | 解 |\n|---|--:|--:|--:|--:|--:|--:|---|")
for (p, s, t) in sorted(R):
    if t != "def" or (p, s, "alt1a") not in R:
        continue
    a, b = R[p, s, "def"], R[p, s, "alt1a"]
    o = opt[p]
    if logs:
        b["bound"] = max(b["bound"], min(floor(p, s), float("inf") if b["objective"] is None else b["objective"]))
    sh = 100 * (b["bound"] - a["bound"]) / (o - a["bound"]) if abs(o - a["bound"]) > 1e-9 * max(1, abs(o)) else 0.0
    SH.setdefault(p, []).append(sh)
    k = 0 if sh > 1 else 2 if sh < -1 else 1
    cnt["下界"][k] += 1
    ao, bo = a["objective"], b["objective"]
    if ao is None or bo is None:
        j = 1 if ao == bo else 0 if ao is None else 2
    else:
        d = (ao - bo) / max(1, abs(o)) * (1 if o >= a["bound"] - 1e-6 * max(1, abs(o)) else -1)
        j = 0 if d > 1e-6 else 2 if d < -1e-6 else 1
    cnt["解"][j] += 1
    w = " WARN" if a.get("warn") or b.get("warn") else ""
    print(f"| {p} | {s} | {a['bound']:.9g} | {b['bound']:.9g} | {sh:.1f} | {ao} | {bo} | {'良同悪'[j]}{w} |")
for k, v in cnt.items():
    print(k, "良 %d・同 %d・悪 %d" % tuple(v))
G = ["dano3_5", "lotsize", "csched008", "neos-3024952-loue", "50v-10", "sing326", "sct2", "b1c1s1"]
v = [x for p in G for x in SH.get(p, [])]
print("良い 8 問の縮みの平均 %.1f%% (%d 本)" % (sum(v) / max(1, len(v)), len(v)))
