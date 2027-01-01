"""既定の走で、反復の上限で止まった強分枝の子の数えと罰金の大きさ: python capcount.py 出力.jsonl 並べる数 秒 [問題…] (なければ P58)。1T・種 1。
根と先頭 200 節だけを数える。診断 `ENOMOTO_MIP_SBCAPPEN=g` の行 `SBCAP 節 深さ 列 上か 上限 節の値 隙間 下界 記録した伸び 罰金 緩めた値 無限の項 |d|最大 θ 混ぜた値`
(値はどれも節の値との差) と、測った候補ごとの `SBCAP1`"""
import json, math, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from measure import CACHE, R, mark
out, par, tl = sys.argv[1], int(sys.argv[2]), sys.argv[3]; P = json.load(open(R / "analysis/lcggain_20261208/p58.json")); ps = sys.argv[4:] or (list(P) if isinstance(P, list) else list(P))
def go(p):
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_REL_GAP": "1e-4", "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_SBCAPPEN": "g", "PYTHONPATH": str(R / "python")}
    with tempfile.TemporaryFile("w+") as f:
        o = subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(CACHE / f"{p}.mps"), "--time-limit", tl, "--threads", "1"], env=e, stdout=subprocess.PIPE, stderr=f, text=True, cwd="/").stdout; f.seek(0)
        T = [l.split() for l in f if l.startswith("SBCAP")]
    try: q = json.loads(o.strip().splitlines()[-1])
    except Exception: q = {}
    L = [list(map(float, t[1:])) for t in T if t[0] == "SBCAP" and int(t[1]) <= 200]; r = {"p": p, "status": q.get("status"), "nodes": q.get("nodes"), "time": q.get("time"), "cands": sum(t[0] == "SBCAP1" and int(t[1]) <= 200 for t in T), "rows": L}
    with open(out, "a") as f: f.write(json.dumps(r) + "\n")
def show():
    print("問題 | 節 | 測った子 | 上限で停止 (割合) | 伸び 0 | うち −∞ | 罰金あり | 罰金>0 | 罰金/隙間 中央値・最大 | θ で混ぜた値>0 | 混ぜた値/隙間 中央値・最大 | 混ぜた値が罰金より大"); tot = [0] * 7
    med = lambda v: sorted(v)[len(v) // 2] if v else float("nan")
    for r in map(json.loads, open(out)):
        L = r["rows"]; n = 2 * r["cands"]; Z = [x for x in L if x[8] <= 1e-9]; I = [x for x in Z if x[7] == -math.inf]; Q = [x for x in Z if x[9] == x[9]]; g = lambda x, k: min(x[k] / x[6], 1.0) if 0 < x[6] < 1e15 else float("nan")
        A = [g(x, 9) for x in Q if x[9] > 1e-9 and g(x, 9) == g(x, 9)]; B = [g(x, 14) for x in I if x[14] > 1e-9 and g(x, 14) == g(x, 14)]; w = sum(x[14] > max(x[9], 1e-9) for x in I if x[9] == x[9])
        tot = [a + b for a, b in zip(tot, (n, len(L), len(Z), len(I), len(Q), sum(x[9] > 1e-9 for x in Q), sum(x[14] > 1e-9 for x in I)))]
        print(f"{r['p']:24}{r['nodes']!s:>8} {n:6} {len(L):6} ({len(L) / max(n, 1):.2f}) {len(Z):6} {len(I):6} {len(Q):6} {sum(x[9] > 1e-9 for x in Q):6} {med(A):.3g}・{max(A, default=float('nan')):.3g} {sum(x[14] > 1e-9 for x in I):6} {med(B):.3g}・{max(B, default=float('nan')):.3g} {w}")
    print("合計 (測った子, 停止, 伸び 0, −∞, 罰金あり, 罰金>0, 混ぜた値>0)", tot)
if __name__ == "__main__":
    if tl != "0":
        mark("capcount")
        with ThreadPoolExecutor(par) as ex: list(ex.map(go, ps))
    show()
