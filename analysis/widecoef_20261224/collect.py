"""lp_fuzz_wide の失敗を集めて分ける。使い方: collect.py lp|mip 数 [開始] [分割数=4] [--stages] > 表

各失敗に: 決め打ちの点 x0 の破れ (厳密な有理数で計算)、HiGHS の答え、当方の答えと行の破れ (絶対、行の最大係数に対する相対)、
前処理の段で実行不能と言ったか。--stages を付けると、環境変数で段を切った時の答えも並べる。
"""
import os, subprocess, sys, json, io, contextlib
from fractions import Fraction as F
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../../scripts"))
STAGES = {"前処理の消去なし": {"ENOMOTO_DBG_SKIP": "all"}, "尺度なし": {"ENOMOTO_T_RUIZ_ITERS": "0"}, "両方なし": {"ENOMOTO_DBG_SKIP": "all", "ENOMOTO_T_RUIZ_ITERS": "0"}}


def worst(p, x):
    lo, up, it, c, rows = p
    ab, rel = F(0), F(0)
    X = [F(v) for v in x]
    for r, l, u in rows:
        a = sum(F(v) * X[j] for j, v in r)
        d = max(F(l) - a if l > -1e300 else F(0), a - F(u) if u < 1e300 else F(0), F(0))
        ab, rel = max(ab, d), max(rel, d / F(max(1.0, max(abs(v) for _, v in r))))
    b = max([max(F(l) - v, v - F(u), F(0)) for v, l, u in zip(X, lo, up)])
    return float(ab), float(rel), float(b)


def work(kind, a, b, only):
    import lp_fuzz_wide as W
    import random, math
    for s in (only or range(a, b)):
        p = W.gen(s, kind == "mip")
        refs = None if only else [v for v in (W.highs(p, False), W.highs(p, True)) if v is not None]
        st, obj, x = W.ours(p)
        w = worst(p, x) if x else None
        if only:
            print("@@", json.dumps(dict(seed=s, st=st, obj=obj, w=w)), flush=True)
            continue
        z = W.viol(p, x, 1e-6) if x else None
        if st == "optimal" and any(abs(obj - v) <= 1e-6 * (1 + abs(v)) for v in refs):
            continue
        if st == "optimal" and z is not None and (not refs or z <= min(refs) + 1e-6 * (1 + abs(min(refs)))):
            continue
        # x0 を gen と同じ乱数で作り直す
        g = random.Random(s); n, m = g.randint(8, 40), g.randint(5, 30); lo, up, it = [], [], []
        for _ in range(n):
            t = g.randrange(3); up.append(1.0 if t == 0 else float(g.randint(1, 20)) if t == 1 else 10.0 ** g.randint(1, 5)); it.append(kind == "mip" and (t == 0 or g.random() < 0.3))
        x0 = [float(g.randint(0, int(u))) if i else math.floor(g.uniform(0, u) * 8) / 8 for u, i in zip(up, it)]
        print("@@", json.dumps(dict(seed=s, st=st, obj=obj, w=w, refs=refs, x0=worst(p, x0))), flush=True)


def run(kind, a, b, only=None, env=None):
    cmd = [sys.executable, __file__, "-w", kind, str(a), str(b)] + ([",".join(map(str, only))] if only else [])
    r = subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, "OPENBLAS_NUM_THREADS": "1", **(env or {})})
    if r.returncode:
        sys.exit(r.stderr[-3000:])
    return [json.loads(l[3:]) for l in r.stdout.splitlines() if l.startswith("@@")]


if __name__ == "__main__":
    if sys.argv[1] == "-w":
        work(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), [int(v) for v in sys.argv[5].split(",")] if len(sys.argv) > 5 else None)
        sys.exit()
    av = [v for v in sys.argv[1:] if v != "--stages"]
    kind, N, st, K = av[0], int(av[1]), int(av[2]) if len(av) > 2 else 0, int(av[3]) if len(av) > 3 else 4
    Q = 4 * K
    with ThreadPoolExecutor(K) as ex:
        bad = [d for r in ex.map(lambda k: run(kind, st + N * k // Q, st + N * (k + 1) // Q), range(Q)) for d in r]
        seeds = [d["seed"] for d in bad]
        ext = {k: {d["seed"]: d for d in v} for k, v in zip(STAGES, ex.map(lambda e: run(kind, 0, 0, seeds, e), STAGES.values()))} if "--stages" in sys.argv and seeds else {}
    print(f"{kind} {N} 問 (種 {st}〜): 誤り {len(bad)}")
    f = lambda w: "-" if not w else "%.1e/%.1e/%.0e" % tuple(w)
    for d in bad:
        print(d["seed"], d["st"], d["obj"], "破れ", f(d["w"]), "| HiGHS", d["refs"], "| x0", f(d["x0"]), *[f"| {k}: {v[d['seed']]['st']} {v[d['seed']]['obj']} {f(v[d['seed']]['w'])}" for k, v in ext.items()])
