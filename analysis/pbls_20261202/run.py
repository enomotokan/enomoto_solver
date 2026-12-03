"""PB の局所探索ソルバーと当方の既定を、同じ機械で 1 問ずつ回す (再開できる)。
python run.py 解き手,... [種] [秒]
解き手: nupbo (NuPBO)・nupbo_nc・nupbo_no (切り分け用、正規化を外した版)・decils (DeciLS-PBO、改善の出力と種の引数を足した版。decils_trace.patch)・ours (当方の既定、1 スレッド)。

- 問題: 作業の場所 (環境変数 PBLS_WORK、既定 /home/user/pbls_work) の convert.log で変換できた問題 ("ok" の行)。
- PB の解き手は opb2wecnf で作った wecnf を解かせ、標準出力の `o 値` 行の時刻を手元で記録する (時刻は子プロセスの起動から。
  wecnf の読み込みを含む)。制限時間で SIGTERM を送る (NuPBO はそれで最良解を出して終わる。DeciLS は自分の cutoff で終わる)。
  最後の解を元の MPS の列の値に戻し、元の問題で破れの最大 (viol) と目的値を確かめる (../cpsat_20261202/worker.py の check_viol)。
  `o` の値 (wecnf の満たされない soft 節の重み) は OPB の目的値 − 負の係数の和なので、元の目的値へは最後の解の値に合わせて線形に戻す。
- ours: ../cpsat_20261202/worker.py の ours (scripts/run_miplib_benchmark.py の worker、ENOMOTO_MIP_TRACE_INC で履歴)。
結果は res_s{種}.jsonl に 1 行ずつ足す。"""
import json, os, signal, subprocess, sys, tempfile, time
from pathlib import Path

D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(D.parent / "cpsat_20261202"))
import worker  # noqa: E402

WORK = Path(os.environ.get("PBLS_WORK", "/home/user/pbls_work"))
BIN = Path(os.environ.get("PBLS_BIN", "/home/user/pbls_bin"))


def wecnf(p):
    w = WORK / f"{p}.wecnf"
    if not w.exists():
        subprocess.run([str(BIN / "opb2wecnf"), str(WORK / f"{p}.opb"), str(w)], check=True, capture_output=True, timeout=1800)
    return w


def pb(solver, p, tl, seed):
    w = wecnf(p)
    mp = json.load(open(WORK / f"{p}.map.json"))
    with tempfile.TemporaryDirectory() as td:
        if solver.startswith("nupbo"):
            # nupbo_nc・nupbo_no: 切り分け用に正規化を外した版 (nupbo_nc.patch・nupbo_no.patch)
            name = "NuPBO" + solver[5:]
            cmd = [str(BIN / name), str(w), str(seed)]
        else:
            cmd = [str(BIN / "DeciLS-PBO"), str(w), str(int(tl)), str(seed)]
        t0 = time.time()
        pr = subprocess.Popen(cmd, cwd=td, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        tr, sol, lines = [], None, []
        killed = [False]

        def stop():
            if pr.poll() is None:
                killed[0] = True
                pr.send_signal(signal.SIGTERM)
        import threading
        # DeciLS は自分の cutoff で解を書いて終わるので、SIGTERM は遅らせる (同時に送ると解を書く前に終わる)
        tm = threading.Timer(tl if solver.startswith("nupbo") else tl + 10, stop); tm.start()
        tm2 = threading.Timer(tl + 30, lambda: pr.poll() is None and pr.kill()); tm2.start()
        for l in pr.stdout:
            t = time.time() - t0
            if l.startswith("o "):
                tr.append([round(t, 3), float(l.split()[1])])
            elif l.startswith("s ") and solver.startswith("nupbo"):
                sol = [int(v) for v in l.split()[1:]]
            elif len(lines) < 50:
                lines.append(l.rstrip()[:200])
        pr.wait(); tm.cancel(); tm2.cancel()
        wall = time.time() - t0
        if solver == "decils" and (Path(td) / "solution.res").exists():
            v = open(Path(td) / "solution.res").read().split()
            if tr:
                sol = [int(x) for x in v[1:1 + int(v[0])]]
    r = {"status": "feasible" if tr else "no_solution", "time": wall, "trace": [], "first_solution_time": tr[0][0] if tr else None,
         "killed": killed[0], "tail": lines[-5:]}
    if sol is None or not tr:
        r["objective"] = None
        return r
    # 元の列の値に戻して確かめる
    x = []
    for l, vs in mp["cols"]:
        x.append(l + sum(wt * sol[v - 1] for v, wt in vs))
    viol, obj = worker.check_viol(str(WT / ".miplib_cache" / f"{p}.mps"), x)
    r["viol"], r["objective"] = viol, obj
    # o の値 → 元の目的値: 元 = sign × ((o + neg_sum) / scale + K)、K は最後の解に合わせる
    s, sg = mp["obj_scale"], mp["obj_sign"]
    K = sg * obj - (tr[-1][1] + mp["neg_sum"]) / s
    r["trace"] = [[t, sg * ((o + mp["neg_sum"]) / s + K)] for t, o in tr]
    r["k_check"] = K - mp.get("min_offset", K)  # 対応.json の定数との差 (0 のはず。古い対応.json は min_offset を持たない)
    return r


def main():
    solvers = sys.argv[1].split(",")
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    tl = float(sys.argv[3]) if len(sys.argv) > 3 else 60.0
    probs = [l.split()[0] for l in open(WORK / "convert.log") if " ok " in l]
    # 環境変数 PBLS_PROBS (カンマ区切り) で問題を絞る (切り分け用)
    if os.environ.get("PBLS_PROBS"):
        keep = os.environ["PBLS_PROBS"].split(",")
        probs = [p for p in probs if p in keep]
    out = D / f"res_s{seed}.jsonl"
    done = set()
    if out.exists():
        for l in open(out):
            r = json.loads(l); done.add((r["problem"], r["solver"]))
    for p in probs:
        for s in solvers:
            if (p, s) in done:
                continue
            t0 = time.time()
            try:
                if s == "ours":
                    res = worker.ours(str(WT / ".miplib_cache" / f"{p}.mps"), tl, 1, seed)
                else:
                    res = pb(s, p, tl, seed)
            except Exception as e:  # noqa: BLE001
                res = {"status": "crash", "error": repr(e)[:300]}
            row = {"problem": p, "solver": s, "seed": seed, "tl": tl, "result": res, "wall": round(time.time() - t0, 1), "at": time.strftime("%H:%M:%S")}
            with open(out, "a") as f:
                f.write(json.dumps(row) + "\n")
            print(p, s, res.get("status"), res.get("objective"), res.get("first_solution_time"), res.get("viol"), flush=True)


if __name__ == "__main__":
    main()
