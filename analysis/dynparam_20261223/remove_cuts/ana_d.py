"""b2d・b2e (既定 def5) の P58 の表: python3 ana_d.py [スレッド=1]。(秒+10) の比、問題ごとの bootstrap。解けうる 48 問だけで、除いた 10 問は 1 と数えて 58 問の比も出す。"""
import json, math, random, sys
from pathlib import Path
D = {}; SF = "_t" + sys.argv[1] if sys.argv[1:] and sys.argv[1] != "1" else ""  # 札の終わり
for r in map(json.loads, open(Path(__file__).with_name("res_b.jsonl"))): D[(r["problem"], r["seed"], r["tag"][4:])] = r["result"]
key = lambda x: (x["status"], x["nodes"], x["objective"], x["root_bound"]); lt = lambda x: math.log(min(x["time"], 300) + 10)
def ci(v, extra=0):
    v = list(v.values()) + [[0] * max(1, len(next(iter(v.values()))))] * extra
    f = lambda w: math.exp(sum(map(sum, w)) / sum(map(len, w))); random.seed(1)
    b = sorted(f(random.choices(v, k=len(v))) for _ in range(4000)); return "%.3f [%.3f, %.3f]" % (f(v), b[100], b[3900])
SW = {"mc11", "timtab1", "noswot"}
D = {(p, s, t[:-len(SF)] if SF else t): x for (p, s, t), x in D.items() if (t.endswith(SF) if SF else "_t" not in t)}
for a in ("b2d", "b2e"):
    for S in ((3, 4), (3,), (4,)):
        raw, one, sw = {}, {}, {}; n = [0, 0]; m = 0; bad = []
        for (p, s, t), x in D.items():
            if t != a or s not in S or (p, s, "def5") not in D: continue
            b = D[(p, s, "def5")]; d = lt(x) - lt(b); same = b["status"] == x["status"] == "optimal" and key(b) == key(x)
            raw.setdefault(p, []).append(d); one.setdefault(p, []).append(0 if same else d); m += 1
            if p not in SW: sw.setdefault(p, []).append(0 if same else d)
            n[0] += b["status"] == "optimal"; n[1] += x["status"] == "optimal"
            if b["status"] == x["status"] == "optimal" and abs(b["objective"] - x["objective"]) > 1e-5 * max(1, abs(b["objective"])): bad.append(p)
        print(a, S, m, "比", ci(raw), "同じは1", ci(one), "58問", ci(one, 10), "3問抜き", ci(sw), "解", n, "目的値の違い", bad)
    L = [(lt(x) - lt(D[(p, s, "def5")]), p, s, D[(p, s, "def5")]["time"], x["time"]) for (p, s, t), x in D.items() if t == a and (p, s, "def5") in D and key(x) != key(D[(p, s, "def5")])]
    L.sort(); print(len(L), "道筋違い"); print(" ".join(f"{p}/{s} {b:.0f}→{x:.0f}" for d, p, s, b, x in L[:9])); print(" ".join(f"{p}/{s} {b:.0f}→{x:.0f}" for d, p, s, b, x in L[-14:]))
