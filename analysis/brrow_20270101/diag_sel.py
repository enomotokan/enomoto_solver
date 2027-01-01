"""選んだ分枝の中身: python diag_sel.py 秒 腕 (1eg@10) 問題…。診断 `g` の BRG (強分枝の実測) を節ごとにまとめ、列の一番と行・式の一番の実測の伸びの積、どちらの点数が勝ったか、
BRC (分けた子の実際の伸び) を種類ごとに出す。問題は 3 本同時。節の番号は 1 スレッドで通し"""
import collections, math, os, statistics, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from measure import CACHE, R, mark
def go(p):
    a = sys.argv[2].split("@"); e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_REL_GAP": "1e-4", "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_BRROW": a[0], "PYTHONPATH": str(R / "python")} | ({"ENOMOTO_MIP_BRROW_DMAX": a[1]} if len(a) > 1 else {})
    with tempfile.TemporaryFile("w+") as f:
        subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(CACHE / f"{p}.mps"), "--time-limit", sys.argv[1], "--threads", "1"], env=e, stdout=subprocess.DEVNULL, stderr=f, cwd="/"); f.seek(0)
        G, C = collections.defaultdict(list), collections.defaultdict(list)
        for l in f:
            t = l.split()
            if l.startswith("BRG "): G[int(t[1])].append((int(t[2]), float(t[7]), float(t[8]), t[9] == "1" or t[10] == "1", float(t[11])))
            elif l.startswith("BRC "): C[int(t[2])].append((float(t[5]), t[6] == "1", float(t[4])))
    pr = lambda g: max(g[1], 1e-6) * max(g[2], 1e-6); z = collections.Counter(); R_ = []
    for n, L in G.items():
        L = [g for g in L if not g[3]]; c = [g for g in L if g[0] == -2]; e = [g for g in L if g[0] > -2]
        if not (c and e): z["片方だけ"] += 1; continue
        a, b = max(map(pr, c)), max(map(pr, e)); z["両方測った"] += 1; z["どちらも片側が 0"] += a <= 1e-6 * max(1, 0) or (max(a, b) <= 1e-9); z["式の勝ち"] += b > a; z["列の勝ち"] += a > b; z["同点"] += a == b
        if b > a: R_.append((b / a, next(min(g[1:3]) / max(g[4], 1e-30) for g in e if pr(g) == b)))
    o = [f"== {p}: {dict(z)}"]
    if R_: o.append(f"  式が勝った節の積の比の中央値 {statistics.median(r[0] for r in R_):.3g}、小さい側の伸び/隙間の中央値 {statistics.median(r[1] for r in R_):.3g}")
    for k, v in sorted(C.items()):
        o.append(f"  子 種類 {k} (-2 列・-1 行・0 和・1 クリーク・2 D): {len(v)}、閉じた {sum(x[1] for x in v) / len(v):.3f}、実際の伸びが 0 {sum(x[0] <= 1e-9 and not x[1] for x in v) / len(v):.3f}、強分枝で測っていた {sum(x[2] == x[2] for x in v) / len(v):.2f}、伸びの平均 {statistics.fmean(x[0] for x in v if not x[1] and math.isfinite(x[0])) if any(not x[1] and math.isfinite(x[0]) for x in v) else float('nan'):.4g}")
    return "\n".join(o)
mark("diag_sel")
with ThreadPoolExecutor(3) as ex: [print(o, flush=True) for o in ex.map(go, sys.argv[3:])]
