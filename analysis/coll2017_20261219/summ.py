"""coll2017 の集計 (analysis/rel240d_20261209/summ.py の写しを、集まりと対を引数で選べる形にした): python analysis/coll2017_20261219/summ.py
→ 標準出力 (README の表の元)。HEAD5 の依頼 (2026-12-19): rel240e と同じ指標を def/v021・def/highs・v021/highs で出し、240 問の値と並べる。
- coll2017 (この置き場の res_s*.jsonl・res_retake_*.jsonl、372 問、正解は solu.json):
  - 対ごと・スレッドごとに: ずらし幾何平均の比 (ずらし 10 秒) と、問題ごとの log の比の平均の 95% 区間 (1.96 × 標準誤差)、
    解けた数 (分母 → 分子)、解なし (分母 → 分子)、片方だけ解けた数、1.25 倍超の遅れ・0.8 倍未満の数、
    時間切れの問題 (対の両方が解けなかった、正解が opt の問題) の主ギャップ・双対ギャップの平均と分子の勝ち / 負け。
  - 食い違い: solu.json との不一致と、同じ (問題, スレッド) の対の最適値の不一致・最適と実行不能の衝突。
  - 記録の最良より悪い答え (result.trace の最良が返した答えより良い回。def だけ記録がある)。
- 240 問 (並べる相手。どれも種 1・600 秒、正解は analysis/rel240c_20261204/solu.json):
  - def/v021: rel240e (今の既定 1f2b738e2 と 0.2.1、同じ台で続けて)。
  - v021/highs: rel240d (0.2.1 と highspy 1.16.1、同じ台で続けて。どちらの腕もソフトは今回と同じ)。
  - def/highs: rel240d の def (b50c32e2b、12-11 の既定。今の既定より前) と highs。今の既定の値ではないので、参考に
    rel240e の def/v021 × rel240d の v021/highs の積 (間接の推定、区間なし) も並べる。
- 状態: highs の "Time limit reached" は時間切れ。killed・crash・not_solved は解けない回として上限 600 秒で数える。
- 台のまじり: 対の 2 つの回の cpu 欄が違えば、その対からその問題を外す (外した数を出す)。
- 読む行: 同じ回の行が複数あれば、取り直しの行を優先し、その中では crash でない行、その中では後の行 (rel240d と同じ)。"""
import collections, glob, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
A = D.parent
TL, SH = 600.0, 10.0
PAIRS = [("def", "v021"), ("def", "highs"), ("v021", "highs")]


def load(pats):
    R = {}
    for f in pats:
        for g in sorted(glob.glob(str(f))):
            for l in open(g, encoding="utf-8"):
                if not l.strip(): continue
                r = json.loads(l); key = (r["problem"], r["cfg"], r["seed"])
                if key in R and R[key].get("retake") and not r.get("retake"): continue
                if key not in R or r.get("retake") or str(r["result"].get("status") or "").lower() != "crash":
                    R[key] = r
    return R


def st(r):
    s = str(r["result"].get("status") or "").lower()
    return "time_limit" if s == "time limit reached" else s
def solved(r): return st(r) in ("optimal", "infeasible")
def t(r): return min(r["result"].get("time") or TL, TL) if solved(r) else TL
def num(v): return v if isinstance(v, (int, float)) and math.isfinite(v) else None
def obj(r): return num(r["result"].get("objective"))
def bnd(r): return num(r["result"].get("bound"))
def same(a, b): return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
def desc(r): return f"{st(r)} {t(r):.1f}s"
def pgap(z, zs):
    if z is None or zs is None: return 1.0
    if abs(z - zs) <= 1e-9 * max(1.0, abs(zs)): return 0.0
    if z * zs < 0: return 1.0
    return abs(z - zs) / max(abs(z), abs(zs))


def compare(R, probs, solu, a_, b_, th):
    """対 a_/b_ (スレッド th) の指標。返り値は dict (組がなければ None)"""
    nu, de = f"{a_}_{th}", f"{b_}_{th}"
    prs, drop = [], 0
    for p in sorted(probs):
        a, b = R.get((p, nu, 1)), R.get((p, de, 1))
        if not a or not b: continue
        if a.get("cpu") != b.get("cpu"): drop += 1; continue
        prs.append(p)
    if not prs: return None
    lr = {p: math.log((t(R[(p, nu, 1)]) + SH) / (t(R[(p, de, 1)]) + SH)) for p in prs}
    v = list(lr.values()); m = sum(v) / len(v)
    se = (sum((x - m) ** 2 for x in v) / (len(v) - 1)) ** 0.5 / len(v) ** 0.5 if len(v) > 1 else float("nan")
    nos = lambda c: sum(obj(R[(p, c, 1)]) is None and st(R[(p, c, 1)]) != "infeasible" for p in prs)
    ref = lambda p: solu[p]["value"] if p in solu and solu[p].get("kind") in ("opt", "best") and solu[p].get("value") is not None else None
    tl_p = [p for p in prs if not solved(R[(p, nu, 1)]) and not solved(R[(p, de, 1)]) and ref(p) is not None]
    g = {}
    for k, f in (("p", obj), ("d", bnd)):
        ga = {p: pgap(f(R[(p, nu, 1)]), ref(p)) for p in tl_p}; gb = {p: pgap(f(R[(p, de, 1)]), ref(p)) for p in tl_p}
        g[k] = (sum(gb.values()) / len(tl_p) if tl_p else None, sum(ga.values()) / len(tl_p) if tl_p else None,
                sum(ga[p] < gb[p] - 1e-9 for p in tl_p), sum(ga[p] > gb[p] + 1e-9 for p in tl_p))
    return dict(n=len(prs), drop=drop, ratio=math.exp(m), lo=math.exp(m - 1.96 * se), hi=math.exp(m + 1.96 * se),
                sb=sum(solved(R[(p, de, 1)]) for p in prs), sa=sum(solved(R[(p, nu, 1)]) for p in prs),
                nb=nos(de), na=nos(nu),
                only_b=[p for p in prs if solved(R[(p, de, 1)]) and not solved(R[(p, nu, 1)])],
                only_a=[p for p in prs if solved(R[(p, nu, 1)]) and not solved(R[(p, de, 1)])],
                slow=sorted((p for p in prs if math.exp(lr[p]) > 1.25), key=lambda p: -lr[p]),
                good=sorted((p for p in prs if math.exp(lr[p]) < 0.8), key=lambda p: lr[p]),
                ntl=len(tl_p), gp=g["p"], gd=g["d"], lr=lr, nu=nu, de=de)


def checks(R, probs, solu, arms):
    bad = []
    for (p, c, s), r in sorted(R.items()):
        sol = solu.get(p); o = obj(r)
        if not sol: continue
        if sol["kind"] == "inf" and (st(r) in ("optimal", "feasible") or o is not None): bad.append(f"{p} {c}: 既知は実行不能なのに {st(r)} {o}")
        if sol["kind"] == "opt" and st(r) == "infeasible": bad.append(f"{p} {c}: 既知の最適値 {sol['value']} があるのに実行不能")
        if sol["kind"] == "opt" and st(r) == "optimal" and o is not None and not same(o, sol["value"]): bad.append(f"{p} {c}: 最適値 {o} が既知の {sol['value']} と違う")
        if sol["kind"] in ("opt", "best") and o is not None and sol["value"] is not None and o < sol["value"] - 1e-6 * max(1.0, abs(sol["value"])):
            bad.append(f"{p} {c}: 解 {o} が既知の値 {sol['value']} より良い (MIPLIB は最小化)")
    for th in ("t1", "t4"):
        for a_, b_ in PAIRS:
            for p in sorted(probs):
                a, b = R.get((p, f"{a_}_{th}", 1)), R.get((p, f"{b_}_{th}", 1))
                if not a or not b: continue
                if st(a) == "optimal" and st(b) == "optimal" and obj(a) is not None and obj(b) is not None and not same(obj(a), obj(b)):
                    bad.append(f"{p} {th}: {a_} の最適値 {obj(a)} 対 {b_} {obj(b)}")
                if {st(a), st(b)} == {"optimal", "infeasible"}: bad.append(f"{p} {th}: 最適と実行不能 ({a_} {st(a)}、{b_} {st(b)})")
    return bad


# ---- coll2017
R = load([D / "res_s*.jsonl", D / "res_retake_*.jsonl"])
PJ = json.loads((D / "problems.json").read_text())
P = set(PJ["all"])
SOLU = json.loads((D / "solu.json").read_text())
ARMS = [f"{a}_{th}" for th in ("t1", "t4") for a in ("def", "v021", "highs")]
R = {k: v for k, v in R.items() if k[0] in P}
print(f"coll2017: 行 {len(R)}、設定ごと {dict(sorted(collections.Counter(c for _, c, _ in R).items()))}")
print(f"版 (ver 欄) {dict(collections.Counter(r.get('ver') for r in R.values()))}")
print(f"機械 {dict(collections.Counter(r.get('cpu') for r in R.values()))}")
miss = [(p, a) for p in sorted(P) for a in ARMS if (p, a, 1) not in R]
print(f"足りない回 {len(miss)}" + (f": {miss[:30]}{' …' if len(miss) > 30 else ''}" if miss else ""))
odd = [(p, c, st(r), r.get("max_rss_mb")) for (p, c, s), r in sorted(R.items()) if st(r) in ("", "crash", "killed", "error", "not_solved", "fetch_error")]
print(f"crash・killed・not_solved {len(odd)} (どれも解けない回として数える): {odd}")
bad = checks(R, P, SOLU, ARMS)
print(f"\n== 食い違い (誤答の候補) {len(bad)} 件")
for x in bad: print("  ", x)
lost = []
for (p, c, s_), r in sorted(R.items()):
    tr = r["result"].get("trace") or []
    o = obj(r)
    if not tr or o is None: continue
    zs = [float(b) for _, b in tr]
    sg = -1.0 if same(zs[-1], -o) and not same(zs[-1], o) else 1.0
    zb, zo = min(zs), sg * o
    if zb < zo and not same(zb, zo): lost.append(f"{p} {c}: 記録の最良 {sg * zb:.10g} / 返した答え {o:.10g} ({st(r)})")
print(f"\n== 記録の最良より悪い答えを返した回 {len(lost)} 件")
for x in lost: print("  ", x)

C = {}
for th in ("t1", "t4"):
    for a_, b_ in PAIRS:
        c = compare(R, P, SOLU, a_, b_, th)
        if not c: continue
        C[(a_, b_, th)] = c
        print(f"\n== coll2017 {th}: {a_} / {b_} (1 より小さければ {a_} が速い): 組 {c['n']} (台が違うので外した {c['drop']})、"
              f"比 {c['ratio']:.3f} [{c['lo']:.3f}, {c['hi']:.3f}]、解けた数 {b_} {c['sb']} → {a_} {c['sa']}、解なし {c['nb']} → {c['na']}")
        f = lambda p: f"{p} {math.exp(c['lr'][p]):.2f}: {a_} {desc(R[(p, c['nu'], 1)])} / {b_} {desc(R[(p, c['de'], 1)])}"
        print(f"{b_} だけ解けた {len(c['only_b'])}: " + "; ".join(f(p) for p in c["only_b"]))
        print(f"{a_} だけ解けた {len(c['only_a'])}: " + "; ".join(f(p) for p in c["only_a"]))
        print(f"1.25 倍超の遅れ {len(c['slow'])} 問: " + "; ".join(f(p) for p in c["slow"][:30]) + (" …" if len(c["slow"]) > 30 else ""))
        print(f"0.8 倍未満 {len(c['good'])} 問: " + "; ".join(f(p) for p in c["good"][:30]) + (" …" if len(c["good"]) > 30 else ""))

# ---- 240 問 (並べる相手)
S240 = json.loads((A / "rel240c_20261204/solu.json").read_text())
P240 = set(json.loads((A / "rel240d_20261209/problems.json").read_text())["all"])
Re = load([A / "rel240e_20261218/res_s*.jsonl"])
Rd = load([A / "rel240d_20261209/res_s*.jsonl", A / "rel240d_20261209/res_retake_*.jsonl"])
B = {}
for th in ("t1", "t4"):
    B[("def", "v021", th)] = (compare(Re, P240, S240, "def", "v021", th), "rel240e")
    B[("v021", "highs", th)] = (compare(Rd, P240, S240, "v021", "highs", th), "rel240d")
    B[("def", "highs", th)] = (compare(Rd, P240, S240, "def", "highs", th), "rel240d (def は b50c32e2b)")

fm = lambda x: "—" if x is None else f"{x:.4f}"
print("\n== まとめ: collection (372 問) と benchmark (240 問) を並べる (比は分子 / 分母のずらし幾何平均の比、1 より小さければ分子が速い)\n")
print("| スレッド | 対 | 集まり (出どころ) | 組 | 比 | 95% 区間 | 解けた数 (分母 → 分子) | 解なし (分母 → 分子) | 時間切れの問題 | 主ギャップ (分母 → 分子) | 主で分子の勝ち / 負け | 双対ギャップ (分母 → 分子) | 双対で分子の勝ち / 負け |")
print("|---|---|---|---:|---:|---|---|---|---:|---|---|---|---|")
row = lambda th, pr, name, c: (f"| {th} | {pr} | {name} | {c['n']} | {c['ratio']:.3f} | [{c['lo']:.3f}, {c['hi']:.3f}] | {c['sb']} → {c['sa']} | {c['nb']} → {c['na']} | {c['ntl']} | "
                               f"{fm(c['gp'][0])} → {fm(c['gp'][1])} | {c['gp'][2]} / {c['gp'][3]} | {fm(c['gd'][0])} → {fm(c['gd'][1])} | {c['gd'][2]} / {c['gd'][3]} |")
for th in ("t1", "t4"):
    for a_, b_ in PAIRS:
        pr = f"{a_}/{b_}"
        if (a_, b_, th) in C: print(row(th, pr, "collection (coll2017)", C[(a_, b_, th)]))
        c, src = B[(a_, b_, th)]
        if c: print(row(th, pr, f"benchmark 240 ({src})", c))
        if (a_, b_) == ("def", "highs"):
            e, d = B[("def", "v021", th)][0], B[("v021", "highs", th)][0]
            if e and d:
                print(f"| {th} | {pr} | benchmark 240 (間接: rel240e def/v021 × rel240d v021/highs) | | {e['ratio'] * d['ratio']:.3f} | | | | | | | | |")
