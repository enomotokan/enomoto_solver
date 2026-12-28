"""軽くした門の秒と、前処理全体に対する割合。python3 gatesec.py > gatesec.txt (直列、1T、REORDER=h、版は es_ok = 軽くした門 + ORBPP_REPROBE の直し)
対象: 元の版で門が 0.05 秒以上だった入力 (gate_240.txt・gate_88.txt・gate_h.txt)。前処理の秒 = 門の始まりから SHRINK presolve end の行 (無ければ終わり) までの壁時計。
門の秒は並べ直しの行の total も足す (開いたときだけ出る)。上限 120 秒、前処理の終わりの行が出たら止める。"""
import os, re, subprocess, sys, time
G = {}
for f in ("gate_h.txt", "gate_88.txt", "gate_240.txt"):
    for l in open(f):
        m = re.search(r"\(([\d.]+)s\)", l)
        if m: G[l.split()[0]] = float(m[1])
P = sorted((p for p in G if G[p] >= 0.05), key=lambda p: -G[p]); print("対象", len(P), "/", len(G))
e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH="/home/user/es_ok/python", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_REORDER="h")
R = []
for p in P:
    q = subprocess.Popen([sys.executable, "/home/user/es_ok/scripts/run_miplib_benchmark.py", "--worker-ours", f"/home/user/enomoto_solver/.miplib_cache/{p}.mps", "--time-limit", "120", "--threads", "1"], env=e, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace")
    t0 = g = r = None; end = "終わりまで"
    for l in q.stderr:
        if t0 is None and (m := re.search(r"REORDER h gate:.*; (\w+) \(([\d.]+)s\)", l)): g, st = float(m[2]), m[1]; t0 = time.time() - g
        elif m := re.search(r"REORDER h: .*total ([\d.]+)s", l): r = float(m[1])
        elif "SHRINK presolve end" in l: end = "前処理の終わり"; break
    t = time.time() - t0; q.kill(); q.wait(); s = g + (r or 0); R.append((100 * s / t, p, st, G[p], g, r, t, end))
R.sort(reverse=True)
for x in R: print(f"{x[1]} {x[2]} 元の門 {x[3]:.3f} 秒 → 軽い門 {x[4]:.3f} 秒 並べ直し {x[5] if x[5] is not None else '-'} 前処理 {x[6]:.2f} 秒 ({x[7]}) 割合 {x[0]:.1f}%")
print("割合 5% 超", [(x[1], round(x[0], 1), round(x[4] + (x[5] or 0), 2)) for x in R if x[0] > 5]); print("1% 超", sum(x[0] > 1 for x in R), "/", len(R), "門の秒の最大", max((x[4], x[1]) for x in R))
