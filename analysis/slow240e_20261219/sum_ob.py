# P58 の PROPB 4 腕 (D・G0・B・BG0) の集計 (deep2.md 11 節)。B・BG0 は blend2 の誤答の直しの後の版、D・G0 は 02b7400a1 (直しで道筋は変わらない)。
# 1T: res_ob2_t1.jsonl (同じ問題で直した版の D・G0 があればそちら)。4T: D・G0 は res_ob2_t4.jsonl、B・BG0 は res_ob3_t4.jsonl。
# 使い方: python3 analysis/slow240e_20261219/sum_ob.py
import json, math, os, statistics
D = os.path.dirname(os.path.abspath(__file__))
OLD, FIX = {"02b7400a1"}, {"59028ad06", "79e1f15a4"}

def load(files, th):
    out = {}
    for f in files:
        for l in open(os.path.join(D, f)):
            r = json.loads(l)
            arm = r["cfg"].rsplit("_t", 1)[0]
            if arm in ("B", "BG0") and r["src"] not in FIX:
                continue
            k = (r["problem"], arm)
            if k in out and out[k]["src"] in FIX and r["src"] not in FIX:
                continue
            out[k] = r
    return out

def t(r):
    res = r["result"]
    return res.get("time", 600.0) if res.get("status") == "optimal" else 600.0

def ci(lr):
    m = statistics.mean(lr); s = statistics.stdev(lr) / math.sqrt(len(lr))
    return math.exp(m), math.exp(m - 1.96 * s), math.exp(m + 1.96 * s)

for th, files in ((1, ["res_ob2_t1.jsonl"]), (4, ["res_ob2_t4.jsonl", "res_ob3_t4.jsonl"])):
    R = load(files, th)
    probs = sorted({p for p, a in R if all((p, x) in R for x in ("D", "G0", "B", "BG0"))})
    print(f"== {th}T: 4 腕そろった問題 {len(probs)}")
    for a in ("D", "G0", "B", "BG0"):
        n = sum(R[(p, a)]["result"].get("status") == "optimal" for p in probs)
        g = math.exp(statistics.mean(math.log(t(R[(p, a)]) + 10) for p in probs)) - 10
        print(f"  {a}: 解けた {n}, 幾何平均 {g:.2f} 秒")
    for a, b in (("G0", "D"), ("B", "D"), ("BG0", "G0"), ("BG0", "D")):
        r, lo, hi = ci([math.log((t(R[(p, a)]) + 10) / (t(R[(p, b)]) + 10)) for p in probs])
        print(f"  {a}/{b}: {r:.3f} ({lo:.3f}–{hi:.3f})")
    for p in probs:
        objs = {a: R[(p, a)]["result"].get("objective") for a in ("D", "G0", "B", "BG0") if R[(p, a)]["result"].get("status") == "optimal"}
        v = list(objs.values())
        if v and max(v) - min(v) > 1e-6 * max(1, abs(max(v))):
            print("  目的値の食い違い:", p, objs)
    for p in probs:
        ts = [t(R[(p, a)]) for a in ("D", "G0", "B", "BG0")]
        if max(ts) + 10 > 1.2 * (min(ts) + 10) and max(ts) > 10:
            print("  ", p, " / ".join("tl" if x >= 600 else f"{x:.1f}" for x in ts))
