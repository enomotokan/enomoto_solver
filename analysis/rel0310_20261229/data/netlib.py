"""Netlib 93 問を版ごとに 1T の単体法で直列・交互に解く: python3 netlib.py 作業の置き場 出力.jsonl 版A 版B [回数 3]。反復数は段階別の計測の出力から。
LPDIR=置き場 で別の LP の集まりを解く (大きい LP 12 問は S/biglp)。
まとめだけ: python3 netlib.py --sum 出力.jsonl 版A 版B"""
import collections, json, math, os, re, statistics as st, subprocess, sys
def work(p):
    import time
    from enomoto_solver import _core
    m = _core.PyModel(); m.read_mps(open(p, encoding="latin-1").read()); t = time.perf_counter(); o = m.solve(lp_solver="simplex", threads=1, log=False); print("@@" + json.dumps([o["status"], o["objective"], time.perf_counter() - t]))
def summ(out, A, B):
    D = collections.defaultdict(list)
    for l in open(out): d = json.loads(l); D[d[0], d[1]].append(d[2:])
    P = sorted({k[0] for k in D if (k[0], A) in D and (k[0], B) in D}); med = lambda p, v: st.median(x[2] for x in D[p, v]); L = []; T = [0, 0]; no = ni = 0
    for p in P:
        a, b = D[p, A][0], D[p, B][0]; ta, tb = med(p, A), med(p, B); T[0] += ta; T[1] += tb; L.append(math.log((tb + .01) / (ta + .01)))
        if a[0] != b[0] or a[1] != b[1]: no += 1; print("目的値か状態が違う", p, a[:2], b[:2])
        if {x[3] for x in D[p, A]} != {x[3] for x in D[p, B]}: ni += 1; print("反復数が違う", p, {x[3] for x in D[p, A]}, {x[3] for x in D[p, B]}, round(ta, 3), round(tb, 3))
    print(f"{len(P)} 問、最適 {sum(D[p, A][0][0] == 'optimal' for p in P)} / {sum(D[p, B][0][0] == 'optimal' for p in P)}、値の違い {no}、反復数の違い {ni}、秒の計 {T[0]:.2f} → {T[1]:.2f}、(秒 + 0.01) の比 {math.exp(sum(L) / len(L)):.4f}")
if sys.argv[1] == "--worker": work(sys.argv[2])
elif sys.argv[1] == "--sum": summ(*sys.argv[2:5])
else:
    S, out, A, B = sys.argv[1:5]; N = int(sys.argv[5]) if len(sys.argv) > 5 else 3; M = os.environ.get("LPDIR", S + "/netlib/mps")
    with open(out, "w") as f:
        for r in range(N):
            for i, n in enumerate(sorted(os.listdir(M))):
                for v in ((A, B), (B, A))[(r + i) % 2]:
                    e = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(PYTHONPATH=f"{S}/{v}/python", ENOMOTO_PROF_PHASES_EXT="1", RAYON_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
                    q = subprocess.run([sys.executable, __file__, "--worker", f"{M}/{n}"], env=e, capture_output=True, text=True); o = [json.loads(l[2:]) for l in q.stdout.splitlines() if l.startswith("@@")]
                    it = sum(int(x) for x in re.findall(r"PROF_PHASES_EXT wall=[\d.]+ms iters=(\d+)", q.stderr)); f.write(json.dumps([n, v] + (o[-1] if o else ["crash", None, 0]) + [it]) + "\n"); f.flush()
    summ(out, A, B)
