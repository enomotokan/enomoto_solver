"""`ACFIX=d` を既定にしたときの、払う手間も含めた (秒+10) の比の見積もり (HEAD5 12-27、Ei45): python3 est_total.py → 標準出力。
- 働く 14 問: 実測の比 (res_w240_s1・res_w240_bad・res_w240_good の同じ問題・同じ道筋の対の、(秒+10) の比の幾何平均)。
- 働かない問題: 既定の秒 t (analysis/rel240f_20261223 の def_t1・def_t4) に、根だけの走査 (scan240_tip.jsonl、1T) の中心の秒 c を足す。
  t + c が 600 秒を越える (時間切れの) 問題は 600 秒で止める (時間切れの問題の比は 1)。4T でも中心は主のスレッドで同じ秒だけ待つとみなす。
- 対象は rel240f の 240 問 (scan240 の P58 の残り 16 問は既定の秒がないので入れない)。"""
import glob, json, math, random
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
T = {}
for f in sorted(glob.glob(str(MAIN / "analysis/rel240f_20261223/res_s*.jsonl"))):
    for l in open(f):
        r = json.loads(l)
        if r["cfg"] in ("def_t1", "def_t4"): T[(r["problem"], r["cfg"][-2:])] = r["result"]["time"]
S = {r["problem"]: r for r in map(json.loads, open(D / "scan240_tip.jsonl"))}
work = {p for p, r in S.items() if any(c["fixed"] + c["tight"] > 0 for c in r["center"])}
csec = {p: sum(c["sec"] for c in r["center"]) + sum(f["sec"] for f in r["fail"]) for p, r in S.items()}
M = {}
for fn in ("res_w240_s1.jsonl", "res_w240_bad.jsonl", "res_w240_good.jsonl"):
    if not (D / fn).exists(): continue
    P = {}
    for r in map(json.loads, open(D / fn)):
        base = r["problem"].rsplit("_p", 1)[0] if "_p" in r["problem"] and r["problem"].rsplit("_p", 1)[1].isdigit() else r["problem"]
        P.setdefault((base, r["problem"], r["seed"], r["tag"][-2:]), {})[r["tag"][:3]] = r["result"]["time"]
    for (b, p, s, th), v in P.items():
        if len(v) == 2: M.setdefault((b, th), []).append(math.log((v["acd"] + 10) / (v["def"] + 10)))
def boot(lr):
    random.seed(1); bs = sorted(math.exp(sum(random.choice(lr) for _ in lr) / len(lr)) for _ in range(10000)); return bs[250], bs[9750]
for th in ("t1", "t4"):
    lr, lz, nw, nz, add, miss = [], [], 0, 0, 0.0, []
    for (p, t), t0 in T.items():
        if t != th: continue
        if p in work:
            if (p, th) in M: lr.append(sum(M[(p, th)]) / len(M[(p, th)])); nw += 1
            else: miss.append(p)
            continue
        c = csec.get(p)
        if c is None: miss.append(p); c = 0.0
        t1 = min(t0 + c, 600.0) if t0 < 600 else t0
        lr.append(math.log((t1 + 10) / (t0 + 10))); lz.append(lr[-1]); nz += 1; add += c
    lo, hi = boot(lr)
    print(f"{th}: {len(lr)} 問 (働く {nw}・働かない {nz})、比 {math.exp(sum(lr) / len(lr)):.4f} [{lo:.4f}, {hi:.4f}]、働かない問題だけの比 {math.exp(sum(lz) / max(1, len(lz))):.4f}、足した中心の秒 {add:.0f}、値のない問題 {miss}")
    print("   働く問題の実測 (対の数):", {p: (round(math.exp(sum(v) / len(v)), 3), len(v)) for (p, t), v in sorted(M.items()) if t == th})
