"""LSUNIFY の P の集計: python analysis/lsunify_20261209/p/summ.py [res_s*.jsonl ...] [--perprob] → 標準出力
(analysis/lsboost_20261202/pdg/summ.py の写し。比べる組だけ変えた)。
比べる組: m 対 def、tf 対 def、tf 対 m (同じスレッドの数、両方そろった (問題, 種))。ずらしは 1 秒、解けない回は 60 秒。
- 比: ずらし幾何平均の比。問題ごとに種の平均の log をとり、問題の間の平均と 95% 区間 (1.96 × 標準誤差)。1 より小さければ左が速い。
- 解けた数、食い違い (最適値の不一致・既知の値 solu.json との不一致)。
- PI: 主ギャップ (SCIP の定義) の 0〜60 秒の積分 / 60 (解が出るまで 1)。既知の値のある問題の全回の平均。
- 主ギャップ: 60 秒の時点 (終わったときの値)、既知の値のある問題の全回の平均。
- 最初の解: first_solution_time のずらし幾何平均 (解なしは 60)。
- 勝ち / 負け (回の単位): 両方解けたら時間、片方だけ解けたら解けた方、両方時間切れなら PI (差 1e-3 以下は引き分け)。
  符号検定の両側 p 値も出す。() 内は差が 1.25 倍を超える回だけ (時間はずらした比、PI は比)。
- 種のぶれの物差し: def の種 2 対 種 1 (同じ版・同じ設定でも種で変わる大きさ)。"""
import collections, glob, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
TL, SH = 60.0, 1.0
PERPROB = "--perprob" in sys.argv
# --int: 整数だけの問題 (plan.py の INTS) を集計する。既定は P の 58 問だけ
INT = "--int" in sys.argv
files = [a for a in sys.argv[1:] if a not in ("--perprob", "--int")] or [str(D / "res_s*.jsonl")]
R = {}
for f in files:
    for g in glob.glob(f):
        for l in open(g, encoding="utf-8"):
            if l.strip():
                r = json.loads(l); R[(r["problem"], r["cfg"], r["seed"])] = r
sys.path.insert(0, str(D.parents[1] / "cbcimpl_20261029"))
from probs import PROBS  # noqa: E402
_keep = set(PROBS)
if INT:
    _kinds = json.loads((D.parents[1] / "cpsat_20261202" / "kinds.json").read_text())
    _keep = {p for p, v in _kinds.items() if v["kind"] in ("bin", "int") and p not in _keep}
R = {k: v for k, v in R.items() if k[0] in _keep}
SOLU = json.loads((D / "solu.json").read_text())
if INT:
    _s2 = json.loads((D.parents[1] / "combo2_20261125" / "s2" / "solu.json").read_text())
    SOLU.update({k: v for k, v in _s2.items() if k not in SOLU})
def st(r): return str(r["result"].get("status") or "").lower()
def solved(r): return st(r) in ("optimal", "infeasible")
def t(r): return min(r["result"].get("time") or TL, TL) if solved(r) else TL
def obj(r):
    v = r["result"].get("objective")
    return v if isinstance(v, (int, float)) and math.isfinite(v) else None
def same(a, b): return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
def ref(p):
    s = SOLU.get(p)
    return s["value"] if s and s.get("kind") in ("opt", "best") and isinstance(s.get("value"), (int, float)) else None
def pgap(v, z):
    if v is None or z is None: return 1.0
    if abs(v - z) <= 1e-9 * max(1.0, abs(z)): return 0.0
    if v * z < 0: return 1.0
    return min(1.0, abs(v - z) / max(abs(v), abs(z)))
def pint(r, z):
    tr = r["result"].get("trace") or []
    acc, last, g = 0.0, 0.0, 1.0
    for tt, v in tr:
        tt = min(tt, TL); acc += g * (tt - last); last = tt; g = pgap(v, z)
    return (acc + g * (TL - last)) / TL
def ft(r):
    v = r["result"].get("first_solution_time")
    return min(v, TL) if isinstance(v, (int, float)) else TL
def sgm(v): return math.exp(sum(math.log(x + SH) for x in v) / len(v)) - SH if v else float("nan")
def mean(v): return sum(v) / len(v) if v else float("nan")
def signp(w, l):
    n = w + l
    if n == 0: return 1.0
    k = min(w, l)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)

crash = [(p, c, s, st(r)) for (p, c, s), r in R.items() if st(r) in ("", "crash", "error", "fetch_error", "killed")]
print(f"行 {len(R)}、crash・取得失敗・打ち切り {len(crash)} {crash[:10]}")
print(f"設定ごとの行の数: {dict(sorted(collections.Counter(c for _, c, _ in R).items()))}")
print(f"ビルドのコミット: {dict(collections.Counter(r.get('commit') for r in R.values()))}")
print(f"機械: {dict(collections.Counter(r.get('cpu') for r in R.values()))}\n")


def cmp(A, B):
    """A (左) 対 B (右)。pairs は (問題, 種A, 種B) の組"""
    pairs = []
    for (p, c, s) in R:
        if c == A[0] and s == A[1] if A[1] else c == A[0]:
            sb = B[1] or s
            if (p, B[0], sb) in R: pairs.append((p, s, sb))
    if not pairs: return None
    byp = collections.defaultdict(list)
    for p, sa, sb in pairs: byp[p].append((sa, sb))
    logs, perprob, bad = [], {}, []
    na = nb = 0; w = l = cw = cl = 0
    pia, pib, ga, gb, fa, fb = [], [], [], [], [], []
    for p, ss in byp.items():
        lr = [math.log((t(R[(p, A[0], sa)]) + SH) / (t(R[(p, B[0], sb)]) + SH)) for sa, sb in ss]
        logs.append(sum(lr) / len(lr)); perprob[p] = math.exp(logs[-1])
        for sa, sb in ss:
            a, b = R[(p, A[0], sa)], R[(p, B[0], sb)]
            na += solved(a); nb += solved(b)
            fa.append(ft(a)); fb.append(ft(b))
            if st(a) == "optimal" and st(b) == "optimal" and obj(a) is not None and obj(b) is not None and not same(obj(a), obj(b)):
                bad.append(f"{p} 種 {sa}: {obj(a)} 対 {obj(b)}")
            if {st(a), st(b)} == {"optimal", "infeasible"}: bad.append(f"{p} 種 {sa}: {st(a)} 対 {st(b)}")
            so = SOLU.get(p)
            for x in (a, b):
                if so and so["kind"] == "opt" and st(x) == "optimal" and obj(x) is not None and not same(obj(x), so["value"]):
                    bad.append(f"{p} {x['cfg']} 種 {x['seed']}: {obj(x)} 対 既知 {so['value']}")
            z = ref(p)
            if z is not None:
                pia.append(pint(a, z)); pib.append(pint(b, z)); ga.append(pgap(obj(a), z)); gb.append(pgap(obj(b), z))
            if solved(a) and solved(b):
                r_ = (t(a) + SH) / (t(b) + SH); w += r_ < 1; l += r_ > 1; cw += r_ < 1 / 1.25; cl += r_ > 1.25
            elif solved(a) != solved(b):
                w += solved(a); l += solved(b); cw += solved(a); cl += solved(b)
            elif z is not None:
                x, y = pint(a, z), pint(b, z)
                if abs(x - y) > 1e-3:
                    w += x < y; l += x > y
                    cw += x * 1.25 < y; cl += y * 1.25 < x
    n = len(logs); m = mean(logs)
    sd = (sum((x - m) ** 2 for x in logs) / (n - 1)) ** 0.5 if n > 1 else 0.0
    h = 1.96 * sd / n ** 0.5
    return dict(nrun=len(pairs), ratio=math.exp(m), lo=math.exp(m - h), hi=math.exp(m + h), na=na, nb=nb, bad=bad,
                pi=(mean(pia), mean(pib)), npi=len(pia), gap=(mean(ga), mean(gb)), first=(sgm(fa), sgm(fb)),
                w=w, l=l, cw=cw, cl=cl, p=signp(w, l), perprob=perprob)


for th in ("t1", "t4"):
    print(f"== {'1' if th == 't1' else '4'} スレッド (比は 左 / 右、1 より小さければ左が速い)\n")
    print("| 左 対 右 | 回 | SGM 比 | 95% 区間 | 解けた数 左 / 右 | PI 左 / 右 (回) | 60 秒の主ギャップ 左 / 右 | 最初の解 SGM 秒 左 / 右 | 勝ち / 負け (1.25 倍超) | 符号検定 p | 食い違い | 速い (< 0.8) | 遅い (> 1.25) |")
    print("|---|---:|---:|---|---|---|---|---|---|---:|---|---|---|")
    for lab, A, B in ((f"m 対 def", (f"m_{th}", None), (f"def_{th}", None)), (f"tf 対 def", (f"tf_{th}", None), (f"def_{th}", None)),
                      (f"tf 対 m", (f"tf_{th}", None), (f"m_{th}", None)), ("def 種 2 対 種 1 (ぶれ)", (f"def_{th}", 2), (f"def_{th}", 1))):
        d = cmp(A, B)
        if d is None: print(f"| {lab} | 0 | — |"); continue
        pp = d["perprob"]
        good = " ".join(f"{p} {pp[p]:.2f}" for p in sorted(pp, key=pp.get) if pp[p] < 0.8) or "—"
        harm = " ".join(f"{p} {pp[p]:.2f}" for p in sorted(pp, key=lambda q: -pp[q]) if pp[p] > 1.25) or "—"
        print(f"| {lab} | {d['nrun']} | {d['ratio']:.3f} | [{d['lo']:.3f}, {d['hi']:.3f}] | {d['na']} / {d['nb']} | "
              f"{d['pi'][0]:.4f} / {d['pi'][1]:.4f} ({d['npi']}) | {d['gap'][0]:.4f} / {d['gap'][1]:.4f} | {d['first'][0]:.3f} / {d['first'][1]:.3f} | "
              f"{d['w']} / {d['l']} ({d['cw']} / {d['cl']}) | {d['p']:.3f} | {'; '.join(d['bad']) or '0'} | {good} | {harm} |")
        if PERPROB: print("  問題ごと: " + " ".join(f"{p} {pp[p]:.2f}" for p in sorted(pp, key=pp.get)))
    print()
