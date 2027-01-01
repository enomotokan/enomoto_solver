"""刻みの数え上げ (数えるだけ。分枝には使わない): python tick.py 出力.jsonl 並べる数 秒 [問題…]
整数列だけの等式 E x = b があると、整数解での式 c x の値は、係数の最大公約数 g の倍数より粗い飛び飛びの値しか取らないことがある。
素数 q について c/g が E の行の張る空間 (mod q) に入れば c = λE + q d なので、c x / g ≡ λ b (mod q)、つまり刻みが q 倍以上になる (十分条件だけ。取りこぼしはありうる)。
q = 2・3・5・7 を見る。節 1・2・4・8… の LP 解で、列 (小数のもの)・行 (整数だけの行の全部)・作った式 (和・クリーク・D) ごとに、
数・刻みが粗いもの・そのうち今の LP の値が今の刻みでは整数で外れていたのに、粗い刻みなら両側に切れるもの、を数える。"""
import json, os, subprocess, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from math import gcd, lcm
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; Q = (2, 3, 5, 7); KIND = ("列", "行", "和", "クリーク", "D")
def ints(c, b=()):
    """係数を最大公約数で割った整数にする。誤差なしで直せなければ None"""
    f = [Fraction(a).limit_denominator(1000) for a in [*c.values(), *b]]
    if any(abs(float(x) - a) > 1e-12 * max(1, abs(a)) for x, a in zip(f, [*c.values(), *b])): return None
    m = lcm(*(x.denominator for x in f)); v = [int(x * m) for x in f]; g = gcd(*v[:len(c)])
    return (dict(zip(c, v)), v[len(c):], g, m) if g else None
class Span:
    """E の行の張る空間 (mod q)。行は {列: 係数}、右辺は列 -1"""
    def __init__(s, q): s.q, s.piv, s.work, s.cut = q, {}, 0, False
    def red(s, r):
        q = s.q; r = {j: a % q for j, a in r.items() if a % q}; todo = [j for j in r if j in s.piv]
        while todo:
            j = todo.pop()
            a = r.get(j)
            if a is None or j not in s.piv: continue
            for k, b in s.piv[j].items():
                v = (r.get(k, 0) - a * b) % q
                if v: 
                    if k not in r and k in s.piv: todo.append(k)
                    r[k] = v
                else: r.pop(k, None)
            s.work += len(s.piv[j])
        return r
    def add(s, r):
        if s.cut: return
        r = s.red(r); js = [j for j in r if j >= 0]
        if not js: return
        j = min(js, key=lambda j: s.cnt.get(j, 0)); i = pow(r[j], -1, s.q); s.piv[j] = {k: a * i % s.q for k, a in r.items()}
        s.cut = s.work > 2e7
    def tick(s, c, g):
        """c/g の値の剰余 (刻みが q 倍以上になるとき)、ならなければ None"""
        r = s.red({j: a // g for j, a in c.items()})
        return None if any(j >= 0 for j in r) else -r.get(-1, 0) % s.q
def terms(s): t = s.split(); return {int(a): float(b) for a, b in zip(t[::2], t[1::2])}
def one(a):
    p, tl = a; f = tempfile.mktemp(prefix=f"tick_{p}_"); t0 = time.time()
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_BRROW="1er", ENOMOTO_MIP_BRROW_DUMP=f)
    try: subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(W / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(tl), "--threads", "1"], env=env, capture_output=True, cwd="/", timeout=tl + 60)
    except subprocess.TimeoutExpired: pass
    res = dict(p=p, nodes=[], eq=0)
    if not os.path.exists(f): return res
    rows, cur, snaps = [], None, []
    for l in open(f):
        k, _, s = l.rstrip("\n").partition(" ")
        if k == "R": lo, up, r = s.split(" ", 2); rows.append((float(lo), float(up), terms(r)))
        elif k == "N": cur = dict(n=int(s), E=[])
        elif k in "FX" and cur: cur[k] = terms(s)
        elif k == "E" and cur: kd, c = s.split(" ", 1); cur["E"].append((int(kd) + 2, terms(c)))
        elif k == "END" and cur: snaps.append(cur); cur = None
    os.unlink(f); res["cut"] = []; old = None
    eqs = [(ints(r, [lo]), r, lo) for lo, up, r in rows if lo == up]; res["eq"] = sum(e[0] is not None for e in eqs)
    for s in snaps:
        fx, x = s["F"], s["X"]
        if fx != old:
            old = fx; sp = []
            for q in Q:
                S = Span(q); S.cnt = {}; L = []
                for e, r, lo in eqs:
                    if e is None: continue
                    c, (b,), _, _ = e; b -= sum(a * int(fx[j]) for j, a in c.items() if j in fx); c = {j: a for j, a in c.items() if j not in fx}
                    if not c: continue
                    h = gcd(*c.values()); 
                    if b % h: continue
                    L.append({j: a // h for j, a in c.items()} | {-1: b // h})
                    for j in c: S.cnt[j] = S.cnt.get(j, 0) + 1
                for r in sorted(L, key=len): S.add(r)
                if S.cut: res["cut"].append((s["n"], q))
                S.work = 0; sp.append(S)
        T = {k: [0, 0, 0, 0] for k in KIND}; ex = []
        C = [(0, {j: 1.0}) for j, v in x.items() if abs(v - round(v)) > 1e-6 and j not in fx] + [(1, r) for lo, up, r in rows if lo != up] + s["E"]; seen = set()
        for kd, c in C:
            c = {j: a for j, a in c.items() if j not in fx}; key = tuple(sorted(c.items()))
            if not c or key in seen or (len(c) == 1 and kd): continue
            seen.add(key); e = ints(c)
            if e is None: continue
            c, _, g, _ = e; v = sum(a // g * x.get(j, 0) for j, a in c.items()); tol = 1e-6 * max(1, sum(abs(a // g) for a in c.values())); fr = abs(v - round(v)) > tol
            t = T[KIND[kd]]; t[0] += 1; t[1] += fr
            hit = [(S.q, r) for S in sp if (r := S.tick(c, g)) is not None]
            if hit:
                w = [(v - r) / q for q, r in hit]; cutn = any(abs(z - round(z)) * q > tol for z, (q, _) in zip(w, hit)); t[2] += cutn; t[3] += cutn and not fr
                if cutn and len(ex) < 3: ex.append((KIND[kd], len(c), round(v, 4), hit))
        res["nodes"].append(dict(n=s["n"], T=T, ex=ex))
    res["sec"] = round(time.time() - t0, 1); return res
if __name__ == "__main__":
    out, par, tl = D / sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
    P = sys.argv[4:] or sorted({json.loads(l)["problem"] for l in open(W / "analysis/structheur_20261218/class.jsonl")})
    done = {json.loads(l)["p"] for l in open(out)} if out.exists() else set(); P = [p for p in P if p not in done]
    with ProcessPoolExecutor(par) as ex:
        for r in ex.map(one, [(p, tl) for p in P]):
            with open(out, "a") as o: o.write(json.dumps(r, ensure_ascii=False) + "\n")
    R = [json.loads(l) for l in open(out)]; tot = {k: [0] * 4 for k in KIND}; hitp = []
    for r in R:
        h = [0] * 4
        for s in r["nodes"]:
            for k in KIND: tot[k] = [a + b for a, b in zip(tot[k], s["T"][k])]; h = [a + b for a, b in zip(h, s["T"][k])]
        if h[2]: hitp.append((r["p"], r["eq"], h, next(s["ex"] for s in r["nodes"] if s["ex"])))
    print("問題", len(R), "節の見本あり", sum(bool(r["nodes"]) for r in R), "整数の等式あり", sum(bool(r["nodes"]) and r["eq"] > 0 for r in R), "消去を途中でやめた", sum(bool(r.get("cut")) for r in R))
    print("種類: [候補, 左辺が小数, 刻みが粗く両側に切れる, そのうち今の刻みでは外れていた]"); [print(" ", k, v) for k, v in tot.items()]
    print("粗い刻みで切れる候補がある問題", len(hitp)); [print(" ", *h) for h in sorted(hitp, key=lambda h: -h[2][2])]
