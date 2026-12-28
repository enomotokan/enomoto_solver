"""判定: python3 judge.py 並べ替え 腕名=結果.jsonl ... [--list N] [--enum 割合]
真の値 = どれかの腕が出した解の整数を丸めて固定し、連続列を LP で解き直した点 (行の破れ 1e-7 以下を有理数で確かめる) のうち最も良い値。
--enum: 整数の組が 4096 以下の種を、その割合だけ全列挙でも解いて真の値に足す。
種類: 悪い最適 (真より 1e-5(1+|真|) を越えて悪い) / 行破れ (元の行・境界・整数を 1e-5 を越えて破る) / 誤って実行不能・非有界 (証拠の解がある) /
実行不能なのに最適 (HiGHS か列挙が実行不能で、証拠の解もない) / 許容差で良い (真より良いが行も整数も許容内。big-M の抜けで、誤りに数えない) / 結論なし / 落ちた"""
import collections, itertools, json, random, sys
from fractions import Fraction as Q
from gen import gen, KIND
from run import highs
inf = float("inf")
def viol(lp, x, ex=False):
    _, lo, up, c, it, rows, a, b = lp; f = Q if ex else float; X = [f(v) for v in x]; m = 0.0
    for j in range(len(x)):
        m = max(m, float(f(lo[j]) - X[j]) if lo[j] > -inf else 0, float(X[j] - f(up[j])) if up[j] < inf else 0, abs(x[j] - round(x[j])) if it[j] else 0)
    for r, l, u in zip(rows, a, b): s = sum(f(v) * X[j] for j, v in r); m = max(m, float(f(l) - s) if l > -inf else 0, float(s - f(u)) if u < inf else 0)
    return m
def witness(lp, x):
    """整数を固定して解き直した値。使えなければ None"""
    st, o, y = highs(lp, fix=[float(round(v)) for v in x])
    if st != "optimal": return None
    y = [float(round(v)) if i else v for v, i in zip(y, lp[4])]; return sum(c * v for c, v in zip(lp[3], y)) if viol(lp, y, True) <= 1e-7 else None
def enum(lp):
    """全列挙: 最も良い値、実行可能な点がなければ None、多すぎれば "big" """
    R = []; k = 1
    for l, u, i in zip(lp[1], lp[2], lp[4]):
        if i: k *= u - l + 1 if u < inf else inf; R.append((l, u))
        if k > 4096: return "big"
    best = None
    for p in itertools.product(*[range(int(l), int(u) + 1) for l, u in R]):
        q = iter(p); fx = [float(next(q)) if i else 0.0 for i in lp[4]]
        if not any(lp[4]) or True:
            if all(lp[4]):
                if viol(lp, fx) > 1e-9: continue
                o = sum(c * v for c, v in zip(lp[3], fx))
            else:
                st, _, _ = r = highs(lp, fix=fx)
                if st in ("unbounded", "primal infeasible or unbounded"): return "unb"
                o = witness(lp, fx) if st == "optimal" else None
            if o is not None and (best is None or o < best): best = o
    return best
def judge(lp, res, en=False):
    """res: 腕 -> 行。戻り値: 真の値, {腕: (種類, 値)}"""
    W = {}
    for a, d in res.items():
        if d["x"]:
            k = tuple(round(v) for v, i in zip(d["x"], lp[4]) if i)
            if k not in W: W[k] = witness(lp, d["x"])
    w = [v for v in W.values() if v is not None]; e = enum(lp) if en else "big"
    if isinstance(e, float): w.append(e)
    t = min(w) if w else None; hs = res.get("highs", {}).get("st", ""); out = {}
    for a, d in res.items():
        st, o = d["st"], d["o"]
        if st == "optimal":
            v = viol(lp, d["x"]); O = sum(c * y for c, y in zip(lp[3], d["x"]))
            k = "行破れ" if v > 1e-5 else "値と解が合わない" if abs(O - o) > 1e-5 * (1 + abs(o)) else None
            if k is None and t is None: k = "実行不能なのに最適" if e is None or "infeasible" in hs else "証拠の解なし"
            if k is None and "unbounded" in hs or e == "unb": k = "非有界なのに最適"
            if k is None: k = "悪い最適" if o > t + 1e-5 * (1 + abs(t)) else "許容差で良い" if o < t - 1e-5 * (1 + abs(t)) else "正"
        elif "infeasible or unbounded" in st: k = "正" if t is None or "unbounded" in hs else "誤って実行不能・非有界"
        elif "infeasible" in st: k = "誤って実行不能" if t is not None else "正"
        elif "unbounded" in st: k = "正" if "unbounded" in hs or a == "highs" else "誤って非有界"
        else: k = "落ちた" if "crash" in st or "exception" in st else "結論なし"
        out[a] = (k, o if st == "optimal" else st)
    return t, out
if __name__ == "__main__":
    A = [x for x in sys.argv[2:] if "=" in x and not x.startswith("--")]; perm = int(sys.argv[1]); opt = dict(x[2:].split("=") for x in sys.argv if x.startswith("--"))
    R = {k: {d["s"]: d for d in map(json.loads, open(f))} for k, f in (x.split("=", 1) for x in A)}; S = sorted(set.intersection(*(set(r) for r in R.values())))
    C = {a: collections.Counter() for a in R}; K = collections.defaultdict(collections.Counter); L = []; fr = float(opt.get("enum", 0)); ne = 0; stc = collections.Counter()
    for s in S:
        res = {a: r[s] for a, r in R.items()}; o = [d["o"] if d["st"] == "optimal" else None for d in res.values()]; en = random.Random(s).random() < fr; lp = None
        if not en and len({d["st"] for d in res.values()}) == 1 and res[next(iter(res))]["st"] in ("optimal", "infeasible") and (o[0] is None or max(o) - min(o) <= 1e-6 * (1 + abs(o[0]))):
            if o[0] is None or all(viol(lp or (lp := gen(s, perm)), d["x"]) <= 1e-5 for d in res.values()):
                for a in R: C[a]["正"] += 1
                stc[next(iter(res.values()))["st"]] += 1; continue
        lp = gen(s, perm); t, out = judge(lp, res, en); ne += en; stc[res["highs"]["st"] if "highs" in res else "?"] += 1
        for a, (k, v) in out.items(): C[a][k] += 1; K[a, k][lp[0]] += 1
        if any(k not in ("正", "許容差で良い") for k, _ in out.values()): L.append((s, lp[0], len(lp[1]), len(lp[5]), t, {a: x for a, x in out.items() if x[0] != "正"}))
    print(f"種 {len(S)} (perm {perm})、HiGHS の状態 {dict(stc)}、列挙の抽出 {ne}")
    for a in R: ts = sorted(d["t"] for d in R[a].values()); print(f"{a}: {dict(C[a])}  秒 中央 {ts[len(ts)//2]} 最大 {ts[-1]}")
    for (a, k), v in sorted(K.items()):
        if k != "正": print("  ", a, k, dict(v))
    for x in L[:int(opt.get("list", 30))]: print(*x)
