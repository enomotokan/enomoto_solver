"""CP-SAT を 1 回解き、ログ (log_search_progress) から改善解・下界を出した部品 (subsolver) と時刻を取って JSON 1 行を結果に足す
(analysis/cpsatab_20261202/one.py の写しに、下界の行 `#Bound 秒 best:値 next:[下界,上界] 部品名` の読み取りを足したもの)。
python one.py 結果.jsonl 問題 ワーカー数 種 秒 札 [CP-SAT の母数 (テキスト形式、空白区切り) ...]
- 問題は ../cpsat_20261202 と同じ (scripts/run_miplib_benchmark.py の fetch、.miplib_cache)。読み込みは model_builder (MPS) → solver "sat"。
- 改善解の行 `#数字 秒 best:値 next:[...] 部品名` から (秒, 値, 部品名)。`#Done`・`#Bound`・`#Model` などは数えない。
- 最初の解の行 `#1` も同じ形。部品名は最後の語 (例 `graph_var_lns (d=... s=... t=... p=... stall=... h=...)` は `graph_var_lns`)。
- ログ全体は logs/札.log.gz (コミットしない)。同じ (問題, ワーカー, 種, 札) の行があれば飛ばす。外から 秒 + 300 秒で止める。"""
import gzip, json, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
out, p, w, seed, tl, tag = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5]), sys.argv[6]
extra = " ".join(sys.argv[7:])
OUT = D / out
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        if (r["problem"], r["workers"], r["seed"], r["tag"]) == (p, w, seed, tag):
            sys.exit(0)
mps = rb.fetch(p, WT / ".miplib_cache")
code = r"""
import json, sys, time
from ortools.linear_solver.python import model_builder as mb
mps, tl, w, seed, extra = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
m = mb.Model()
if not m.import_from_mps_file(mps):
    print("RESULT " + json.dumps({"status": "read_error"})); sys.exit()
s = mb.Solver("sat"); s.enable_output(True); s.set_time_limit_in_seconds(tl)
s.set_solver_specific_parameters(f"num_workers:{w} random_seed:{seed} log_search_progress:true {extra}")
t0 = time.time()
st = s.solve(m); t = time.time() - t0
ok = st in (mb.SolveStatus.OPTIMAL, mb.SolveStatus.FEASIBLE)
print("RESULT " + json.dumps({"status": st.name.lower(), "objective": s.objective_value if ok else None,
      "bound": s.best_objective_bound if ok or st == mb.SolveStatus.INFEASIBLE else None, "time": t}), flush=True)
"""
t0 = time.time()
try:
    pr = subprocess.run([sys.executable, "-c", code, str(mps), str(tl), str(w), str(seed), extra], capture_output=True, text=True, timeout=tl + 300)
    log = pr.stdout + "\n" + pr.stderr
except subprocess.TimeoutExpired as e:
    log = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
with gzip.open(D / "logs" / f"{p}_{tag}_w{w}_s{seed}.log.gz", "wt") as f:
    f.write(log)
rl = [l for l in log.splitlines() if l.startswith("RESULT ")]
res = json.loads(rl[-1][7:]) if rl else {"status": "crash"}
inc = []
for l in log.splitlines():
    mm = re.match(r"#(\d+)\s+([0-9.]+)s\s+best:(\S+)\s+next:\[[^\]]*\]\s+(.*)$", l)
    if mm:
        name = re.sub(r"\s*\(.*$", "", mm.group(4)).strip()
        inc.append([float(mm.group(2)), float(mm.group(3)), name])
# 下界の行 (`#Bound`): (秒, 下界, 部品名)。部品名は最初の語 (例 `bool_core (num_cores=3 ...)` は `bool_core`)。下界の値は最小化形の内側の値
bnd = []
for l in log.splitlines():
    mm = re.match(r"#Bound\s+([0-9.]+)s\s+best:\S+\s+next:\[([^,\]]+),[^\]]*\]\s+(\S+)", l)
    if mm:
        try: bnd.append([float(mm.group(1)), float(mm.group(2)), mm.group(3)])
        except ValueError: pass
# 部品の一覧 (ログの「Subsolvers」・「LNS stats」の表の名前) は札ごとにログで確かめる
row = {"problem": p, "workers": w, "seed": seed, "tl": tl, "tag": tag, "params": extra, "result": res, "inc": inc, "bnd": bnd,
       "first": inc[0][0] if inc else None, "wall": round(time.time() - t0, 1)}
with open(OUT, "a") as f:
    f.write(json.dumps(row) + "\n")
print(p, w, seed, tag, res.get("status"), res.get("objective"), res.get("bound"), len(inc), inc[0] if inc else None, flush=True)
