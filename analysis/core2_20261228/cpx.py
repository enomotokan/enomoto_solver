"""CP-SAT の側の設定だけの切り分け (同じ問題の腕を並列 4 で同時に): python cpx.py 結果.jsonl 秒 種 腕,腕,... 問題...
並列なので秒は粗い (桁の違いだけを読む)。
腕:
  core1    core だけの 1 ワーカー (optimize_with_core、LP なし) = 4 ワーカーの組の core と同じ設定
  lp1      既定の 1 ワーカー (LP あり、core なし)、nolp1 = LP も core もない 1 ワーカー (前処理 + 節学習の探索)
  nopre    core1 + CP-SAT の前処理なし (cp_model_presolve)
  noexp    core1 + MIP の前処理なし (mip_presolve_level 0。目的の 1 本の列はここで展開される)
  noboth   nopre + noexp
  noprobe  core1 + 探りなし (cp_model_probing_level 0)、noamo = noprobe + at-most-one の統合なし (merge_at_most_one_work_limit 0)
  nocover  core1 + cover の最適化なし、nomulti = 1 回に 1 核、nomin = 核の縮めなし
目的の at-most-one の束ね (PresolveObjectiveWithAtMostOne) そのものを切る設定は公開されていないので、at-most-one の材料を減らす noamo で代える。"""
import concurrent.futures as cf, gzip, json, os, re, subprocess, sys, threading, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; L = D / "logs"; L.mkdir(exist_ok=True)
C = "num_workers:1 optimize_with_core:true linearization_level:0 "
ARM = {"core1": C, "lp1": "num_workers:1", "nolp1": "num_workers:1 linearization_level:0", "nopre": C + "cp_model_presolve:false", "noexp": C + "mip_presolve_level:0",
       "noboth": C + "cp_model_presolve:false mip_presolve_level:0", "noprobe": C + "cp_model_probing_level:0",
       "noamo": C + "cp_model_probing_level:0 merge_at_most_one_work_limit:0", "nocover": C + "cover_optimization:false",
       "nomulti": C + "find_multiple_cores:false", "nomin": C + "core_minimization_level:0"}
CODE = r"""
import sys
from ortools.linear_solver.python import model_builder as mb
m = mb.Model(); assert m.import_from_mps_file(sys.argv[1])
s = mb.Solver("sat"); s.enable_output(True); s.set_time_limit_in_seconds(float(sys.argv[2])); s.set_solver_specific_parameters(sys.argv[3])
st = s.solve(m); ok = st.name in ("OPTIMAL", "FEASIBLE")
print("RESULT", st.name, float(s.objective_value) if ok else None, s.best_objective_bound, s.wall_time, flush=True)
"""
lk = threading.Lock()


def one(j):
    p, a = j
    q = subprocess.run([sys.executable, "-c", CODE, str(WT / ".miplib_cache" / f"{p}.mps"), str(tl), ARM[a] + f" random_seed:{seed} log_search_progress:true"],
                       capture_output=True, text=True, timeout=tl + 600)
    txt = q.stdout + "\n" + q.stderr
    with gzip.open(L / f"cpx_{a}_{p}_s{seed}.log.gz", "wt") as f: f.write(txt)
    B = [[float(m[1]), m[2], m[3], m[4]] for l in txt.splitlines() if (m := re.match(r"#Bound\s+([0-9.]+)s\s+best:\S+\s+next:\[([^,\]]*),?([^\]]*)\]\s+(\S+)", l))]
    m = re.search(r"RESULT (\S+) (\S+) (\S+) (\S+)", txt)
    r = dict(problem=p, arm=a, seed=seed, tl=tl, result=list(m.groups()) if m else ["crash", txt[-300:]], bounds=B)
    with lk, open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
    print(p, a, *r["result"], "bounds", len(B), B[-1:] and B[-1], flush=True)


if __name__ == "__main__":
    OUT, tl, seed, arms, probs = D / sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), sys.argv[4].split(","), sys.argv[5:]
    mark = Path(subprocess.run(["git", "rev-parse", "--absolute-git-dir"], cwd=WT, capture_output=True, text=True).stdout.strip()) / "measuring"
    done = {(r["problem"], r["arm"], r["seed"], r["tl"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    mark.write_text(f"pid {os.getpid()}\nwhat core2 cpx.py\n")
    try:
        J = [(p, a) for p in probs for a in arms if (p, a, seed, tl) not in done]
        with cf.ThreadPoolExecutor(4) as ex: list(ex.map(one, J))
    finally:
        mark.unlink(missing_ok=True)
