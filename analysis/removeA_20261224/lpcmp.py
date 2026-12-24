"""束 A の前後で、LP だけを解く道 (整数の印を外した P58 の LP 緩和) が同じかの確かめ: python3 lpcmp.py <前の作業木> <後の作業木> [LP の解法 (既定 simplex)]
MPS の MARKER の行を消し、BV を UP 1 に直した写しを 1 スレッドで解き、目的値 (bit まで) と、診断 `ENOMOTO_SIMPLEX_LUCLOCK_LOG` の
行 (求解ごとの反復・分解の数・再分解のきっかけの数・下界の計算の数。秒と mode は除く) を比べる。1 問 120 秒まで。"""
import json, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
A, B = sys.argv[1:3]; METH = sys.argv[3] if len(sys.argv) > 3 else "simplex"
W = '''
import sys, time
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
sys.path.insert(0, sys.argv[1] + "/scripts")
import run_miplib_benchmark as rb
m, _, _, _ = rb._read_our_model_compat(bh, Path(sys.argv[2]))
r = m.solve(sys.argv[3], False, 120.0, None, None, 1)
print("RES", r["status"], repr(r.get("objective")))
'''
def relax(src, dst):
    import gzip
    op = gzip.open if str(src).endswith(".gz") else open
    with op(src, "rt") as f, open(dst, "w") as g:
        for l in f:
            if "'MARKER'" in l: continue
            if l.startswith(" BV"):
                t = l.split(); l = f" UP {t[1]} {t[2]} 1\n"
            if l[:4] in (" LI ", " UI "):  # 整数の境界 (整数の印を兼ねる) を普通の境界に
                l = (" LO " if l[1] == "L" else " UP ") + l[4:]
            g.write(l)
def one(wt, mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=wt + "/python", ENOMOTO_SIMPLEX_LUCLOCK_LOG="1", ENOMOTO_T_LUCLOCK_LOG_MIN_ITERS="0")
    r = subprocess.run([sys.executable, "-c", W, wt, str(mps), METH], env=env, cwd="/", capture_output=True, text=True)
    lines = [re.sub(r'"secs": [\d.]+, |, "mode": "[^"]*"', "", l) for l in r.stderr.splitlines() if l.startswith("LUCLOCK ")]
    res = [l for l in r.stdout.splitlines() if l.startswith("RES")]
    return (res[0] if res else f"crash {r.returncode} {r.stderr[-300:]}"), lines
def go(p):
    with tempfile.TemporaryDirectory() as t:
        q = Path(t) / "lp.mps"; relax(p, q)
        return p.name, one(A, q), one(B, q)
bad = n = 0; it = 0
with ThreadPoolExecutor(4) as ex:
    for name, a, b in ex.map(go, sorted(p for p in (MAIN / ".miplib_cache").iterdir() if ".mps" in p.name)):
        n += 1; k = sum(json.loads(l[8:])["iters"] for l in a[1]); it += k
        same = a == b; bad += not same
        print("同じ" if same else "違う", name, a[0], "" if a[0] == b[0] else b[0], f"求解 {len(a[1])}/{len(b[1])} 反復 {k}", flush=True)
print(f"{METH}: {n} 問中 違う {bad}、反復の和 {it}")
