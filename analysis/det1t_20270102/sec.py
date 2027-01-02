"""直す前 ÷ 後の 1T の秒。同じバイナリで ENOMOTO_MIP_DET1T だけを替え、1 本ずつ直列に、2 つの腕を続けて回す (順は組ごとに乱数)。
  python3 sec.py run <版の python/> <結果.jsonl> <秒> <問題の一覧> <並び (x1 か qN)>…
  python3 sec.py sum <結果.jsonl> <秒>
qN は analysis/frac_20261226/permute_mps.py の並べ替え (<結果.jsonl>.perm/ に書く)。両腕とも ENOMOTO_MIP_REORDER=0。"""
import json, math, os, random, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]; LC = Path(__file__).with_name("loadcheck.py"); ARM = {"mae": "onilkWPFGRJQ", "ato": "onilkWPFGRJQN"}
O = sys.argv[2 if sys.argv[1] == "sum" else 3]; TL = float(sys.argv[3 if sys.argv[1] == "sum" else 4]); D = [json.loads(l) for l in open(O)] if os.path.exists(O) else []
if sys.argv[1] == "run":
    V, L, Q = sys.argv[2], open(sys.argv[5]).read().split(), sys.argv[6:]; PD = Path(O + ".perm"); PD.mkdir(exist_ok=True); done = {(d["p"], d["q"], d["arm"]) for d in D}
    for q in Q:
        for p in L:
            f = R / ".miplib_cache" / f"{p}.mps"
            if q != "x1":
                g = PD / f"{p}__{q}.mps"
                if not g.exists(): subprocess.run([sys.executable, "-I", R / "analysis/frac_20261226/permute_mps.py", f, g, q[1:]], check=True)
                f = g
            a = list(ARM); random.Random(f"{p}:{q}").shuffle(a)
            for x in a:
                if (p, q, x) in done: continue
                e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "PYTHONPATH": V, "ENOMOTO_MIP_DET1T": ARM[x]} | ({} if q == "x1" else {"ENOMOTO_MIP_REORDER": "0"})
                r = subprocess.run([sys.executable, LC, "--w", str(f), str(TL)], env=e, capture_output=True, text=True, errors="replace")
                o = [l[2:] for l in r.stdout.splitlines() if l.startswith("@@")]; v, t = json.loads(o[0]) if o else (["異常", r.stderr[-300:]], TL)
                open(O, "a").write(json.dumps(dict(p=p, q=q, arm=x, v=v, t=round(t, 2)), ensure_ascii=False) + "\n")
else:
    M = {(d["p"], d["q"], d["arm"]): d for d in D}; K = [(p, q) for p, q, x in M if x == "ato" and (p, q, "mae") in M]; r = random.Random(1)
    ok = lambda d: "time" not in str(d["v"][0]).lower() and d["v"][0] != "異常"; s = lambda d: min(d["t"], TL) if ok(d) else TL
    lr = {k: math.log((s(M[*k, "mae"]) + 10) / (s(M[*k, "ato"]) + 10)) for k in K}; g = lambda v: math.exp(sum(v) / len(v)); P = sorted({p for p, _ in K})
    b = sorted(g([lr[k] for p in (r.choice(P) for _ in P) for k in K if k[0] == p]) for _ in range(2000))
    print(f"{len(K)} 組、前 ÷ 後 {g(list(lr.values())):.3f} [{b[50]:.3f}, {b[1949]:.3f}] (1 より大きいと後が速い)、解けた {sum(ok(M[*k, 'mae']) for k in K)} → {sum(ok(M[*k, 'ato']) for k in K)}")
    for q in sorted({q for _, q in K}): print(" ", q, f"{g([v for k, v in lr.items() if k[1] == q]):.3f}")
    both = [k for k in K if ok(M[*k, "mae"]) and ok(M[*k, "ato"])]; df = [k for k in both if M[*k, "mae"]["v"] != M[*k, "ato"]["v"]]
    print(f"両方解けた {len(both)} 組のうち、値・下界・節・反復が違うもの {len(df)}:", df); print("異常:", [k for k, d in M.items() if d["v"][0] == "異常"])
    for k in sorted(K, key=lambda k: lr[k])[:5] + sorted(K, key=lambda k: -lr[k])[:5]: print("  ", *k, f"{math.exp(lr[k]):.2f}", s(M[*k, "mae"]), s(M[*k, "ato"]))
