"""7.4 節の P の比べの集計: python analysis/speedup_20261204/psumm.py → 標準出力 (psumm.txt の元)。
fix (直し一式、既定) / off (4 つを =0) の比 (1 より小さければ fix が速い)。スレッド別 (1・4)、種ごとと種 1〜3 まとめて。
- 比: ずらし幾何平均の比 (ずらし 10 秒、解けない回は 60 秒)。(問題, 種) ごとの log の比の平均と 95% 区間 (1.96 × 標準誤差)。
- 解けた数、片方だけ解けた (問題, 種)、1.25 倍超の遅れ・0.8 倍未満の問題 (種 3 回のずらし幾何平均で)。
- 食い違い: MIPLIB の既知の値 (analysis/rel240b_20261203/solu.json) との不一致と、同じ (問題, 種) の 2 つの腕の最適値の不一致。"""
import collections, glob, json, math
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
TL, SH = 60.0, 10.0
SOLU = json.loads((WT / "analysis/rel240b_20261203/solu.json").read_text())
R = {}
for g in sorted(glob.glob(str(D / "p_t*_s*.jsonl"))):
    for l in open(g):
        if l.strip():
            r = json.loads(l); R[(r["threads"], r["seed"], r["problem"], r["cfg"])] = r
st = lambda r: str(r["result"].get("status") or "").lower()
ok = lambda r: st(r) in ("optimal", "infeasible")
t = lambda r: min(r["result"].get("time") or TL, TL) if ok(r) else TL
def obj(r):
    v = r["result"].get("objective"); return v if isinstance(v, (int, float)) and math.isfinite(v) else None
same = lambda a, b: abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
def ref(p):
    s = SOLU.get(p); return s.get("opt") if isinstance(s, dict) else (s if isinstance(s, (int, float)) else None)
commits = collections.Counter(r["commit"] for r in R.values())
print("版:", dict(commits))
for th in (4, 1):
    seeds = sorted({k[1] for k in R if k[0] == th})
    if not seeds: continue
    print(f"\n## {th}T (種 {seeds})")
    for sel in [[s] for s in seeds] + ([seeds] if len(seeds) > 1 else []):
        pairs = [(k[2], k[1]) for k in R if k[0] == th and k[1] in sel and k[3] == "fix" and (th, k[1], k[2], "off") in R]
        if not pairs: continue
        lr = [math.log((t(R[(th, s, p, 'fix')]) + SH) / (t(R[(th, s, p, 'off')]) + SH)) for p, s in pairs]
        m = sum(lr) / len(lr); se = (sum((x - m) ** 2 for x in lr) / max(1, len(lr) - 1)) ** 0.5 / math.sqrt(len(lr))
        nf = sum(ok(R[(th, s, p, 'fix')]) for p, s in pairs); no = sum(ok(R[(th, s, p, 'off')]) for p, s in pairs)
        print(f"- 種 {sel}: {len(pairs)} 組、比 fix/off {math.exp(m):.3f} [{math.exp(m - 1.96 * se):.3f}, {math.exp(m + 1.96 * se):.3f}]、解けた数 off {no} → fix {nf}")
    ps = sorted({k[2] for k in R if k[0] == th})
    per = {}
    for p in ps:
        x = [(t(R[(th, s, p, 'fix')]) + SH, t(R[(th, s, p, 'off')]) + SH) for s in seeds if (th, s, p, 'fix') in R and (th, s, p, 'off') in R]
        if x: per[p] = math.exp(sum(math.log(a / b) for a, b in x) / len(x)), x
    slow = sorted([p for p in per if per[p][0] > 1.25], key=lambda p: -per[p][0]); fast = sorted([p for p in per if per[p][0] < 0.8], key=lambda p: per[p][0])
    fmt = lambda p: f"{p} {per[p][0]:.2f} (" + ", ".join(f"{a - SH:.1f}/{b - SH:.1f}" for a, b in per[p][1]) + ")"
    print(f"- 1.25 倍超の遅れ (fix/off、秒は fix/off) {len(slow)}: " + "; ".join(map(fmt, slow)))
    print(f"- 0.8 倍未満 {len(fast)}: " + "; ".join(map(fmt, fast)))
    only = [(p, s, c) for p in ps for s in seeds for c in ("fix", "off") if (th, s, p, "fix") in R and (th, s, p, "off") in R
            and ok(R[(th, s, p, c)]) and not ok(R[(th, s, p, "off" if c == "fix" else "fix")])]
    print(f"- 片方だけ解けた: " + ", ".join(f"{p} 種{s} {c} だけ" for p, s, c in only))
    bad = []
    for k, r in R.items():
        if k[0] != th or st(r) != "optimal": continue
        z, z0 = obj(r), ref(k[2])
        if z is not None and z0 is not None and not same(z, z0): bad.append(f"{k[2]} 種{k[1]} {k[3]} {z} (既知 {z0})")
    for p in ps:
        for s in seeds:
            a, b = R.get((th, s, p, "fix")), R.get((th, s, p, "off"))
            if a and b and st(a) == st(b) == "optimal" and obj(a) is not None and obj(b) is not None and not same(obj(a), obj(b)):
                bad.append(f"{p} 種{s} 腕の間 {obj(a)} / {obj(b)}")
            if a and b and {st(a), st(b)} == {"optimal", "infeasible"}: bad.append(f"{p} 種{s} 最適と実行不能の衝突")
    print(f"- 食い違い: {len(bad)} " + "; ".join(bad))
    crash = [k for k, r in R.items() if k[0] == th and st(r) not in ("optimal", "infeasible", "time_limit")]
    print(f"- crash など: {crash}")
