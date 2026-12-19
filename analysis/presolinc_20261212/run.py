"""前処理の終わり・根の LP の終わり・根の終わりに暫定解があるかを、enomoto と HiGHS 1.16.1 で測る (HEAD5 の依頼 2026-12-12、README)。
python run.py K → shards.json の分担 K (0〜3) を res2_sK.jsonl に足す (2 回目、README 8 節。途中から再開できる。済んだ (問題, 腕) は飛ばす。
ソルバーは同時に 1 つ。同じ問題の 4 腕は同じ台で続けて解く)。
1 回目 (res.jsonl、08ccc381d) は `python run.py --v1 [開始 [終わり]]` だった (root_end で打ち切り。README 7 節の欠陥がある)。
- 問題: analysis/rel240d_20261209/problems.json の all (240 問)。腕: ours_t1・ours_t4・highs_t1・highs_t4 (同じ問題の 4 回を続けて解く)。種 1、120 秒。
- ours: 診断 `ENOMOTO_MIP_PHASE_INC` (段の時刻、`MIP-PHASE 名 秒 値`) と `ENOMOTO_MIP_TRACE_INC` (暫定解、`MIP-INC 秒 値`) の行を集める。
  2 回目は `root_heur_end` (根の発見法の後、木の入口) の行が出たら打ち切る (1 回目は `root_end`)。成分分解した問題は段の印の代わりに
  `compsplit` の印が出るので打ち切らず、120 秒か終わりまで回す。
- highs: highspy で log_to_console、`mip_max_nodes = 1` (根と 1 ノードで止まる)、mip_rel_gap = 0、threads。ログの解の行 (出どころの文字、
  Expl.、時刻、BestSol) と、終わりの報告の前処理の秒・状態を残す。
"""
import json, os, re, subprocess, sys, threading, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
TL = 120

if len(sys.argv) > 1 and sys.argv[1] == "--highs":  # 子の側: HiGHS を 1 回解く
    import highspy
    h = highspy.Highs()
    for k, v in (("log_to_console", True), ("output_flag", True), ("threads", int(sys.argv[3])), ("time_limit", float(TL)),
                 ("mip_rel_gap", 0.0), ("mip_max_nodes", 1), ("random_seed", 1)):
        h.setOptionValue(k, v)
    h.readModel(sys.argv[2])
    h.run()
    info = h.getInfo()
    print("RESULT " + json.dumps({"status": h.modelStatusToString(h.getModelStatus()), "primal_solution_status": info.primal_solution_status,
                                  "objective": info.objective_function_value if info.primal_solution_status == 2 else None,
                                  "nodes": info.mip_node_count, "time": h.getRunTime()}), flush=True)
    sys.exit(0)

import run_miplib_benchmark as rb  # noqa: E402
PROBS = json.loads((WT / "analysis/rel240d_20261209/problems.json").read_text())["all"]
if len(sys.argv) > 1 and sys.argv[1] == "--v1":
    lo = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    hi = int(sys.argv[3]) if len(sys.argv) > 3 else len(PROBS)
    OUT, KILL = D / "res.jsonl", "root_end"
else:
    K = int(sys.argv[1])
    PROBS = json.loads((D / "shards.json").read_text())["shards"][K]
    lo, hi = 0, len(PROBS)
    OUT, KILL = D / f"res2_s{K}.jsonl", "root_heur_end"
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
DIRTY = subprocess.run(["git", "-C", str(WT), "diff", "--stat", "HEAD", "--", "src"], capture_output=True, text=True).stdout.strip()
def _cpu():
    m = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
    return f"{m} / {int(next(l.split()[1] for l in open('/proc/meminfo') if l.startswith('MemTotal:'))) / 2**20:.0f} GB"
CPU = _cpu()
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["arm"]))

def run_ours(mps, th):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_PHASE_INC": "1", "ENOMOTO_MIP_TRACE_INC": "1", "ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": "1",
                "OPENBLAS_NUM_THREADS": "1"})
    t0 = time.time()
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                          cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    phases, incs, ev = {}, [], threading.Event()
    def rd():
        for l in pr.stderr:
            if l.startswith("MIP-PHASE "):
                _, n, t, z = l.split(); phases.setdefault(n, [float(t), float(z)])
                if n == KILL: ev.set()
            elif l.startswith("MIP-INC "):
                _, t, z = l.split(); incs.append([float(t), float(z)])
    out = []
    th_r = threading.Thread(target=rd, daemon=True); th_r.start()
    th_o = threading.Thread(target=lambda: out.append(pr.stdout.read()), daemon=True); th_o.start()
    killed = None
    while pr.poll() is None:
        if ev.wait(0.2):
            time.sleep(0.2); pr.kill(); killed = KILL; break
        if time.time() - t0 > TL + 60:
            pr.kill(); killed = "wall"; break
    pr.wait(); th_r.join(5); th_o.join(5)
    res = None
    for l in (out[0] if out else "").splitlines():
        if l.startswith("{"):
            try: res = json.loads(l)
            except ValueError: pass
    keep = {k: res.get(k) for k in ("status", "objective", "bound", "time", "nodes", "first_solution_time")} if res else None
    return {"phases": phases, "incs": incs, "killed": killed, "result": keep, "returncode": pr.returncode, "wall": round(time.time() - t0, 1)}

ROW = re.compile(r"^\s?([A-Za-z ])\s+(\d+)\s+(\d+)\s+(\d+)\s+\S+\s+(\S+)\s+(\S+)\s+.*?(\d+(?:\.\d+)?)s\s*$")
def run_highs(mps, th):
    t0 = time.time()
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1")
    try:
        pr = subprocess.run([sys.executable, __file__, "--highs", str(mps), str(th)], capture_output=True, text=True, timeout=TL + 120, env=env)
        log, rc = pr.stdout, pr.returncode
    except subprocess.TimeoutExpired as e:
        log, rc = (e.stdout.decode() if isinstance(e.stdout, bytes) else e.stdout) or "", "timeout"
    sols, res, pre_t, restarts = [], None, None, 0
    in_table = False
    for l in log.splitlines():
        if l.startswith("RESULT "):
            res = json.loads(l[7:]); continue
        if l.startswith("Src  Proc."):
            in_table = True; continue
        if "restarting" in l: restarts += 1
        m = re.search(r"^\s+([\d.]+) \(Presolve\)", l)
        if m: pre_t = float(m.group(1))
        if in_table:
            m = ROW.match(l)
            if m and m.group(1).strip():
                sols.append({"src": m.group(1), "proc": int(m.group(2)), "expl": int(m.group(4)), "best_sol": m.group(6), "t": float(m.group(7))})
        if l.startswith("Solving report"): in_table = False
    return {"sols": sols, "presolve_time": pre_t, "restarts": restarts, "result": res, "returncode": rc, "wall": round(time.time() - t0, 1),
            "log_tail": log.splitlines()[-3:] if res is None else None}

for p in PROBS[lo:hi]:
    arms = [a for a in ("ours_t1", "ours_t4", "highs_t1", "highs_t4") if (p, a) not in done]
    if not arms: continue
    try: mps = rb.fetch(p, WT / ".miplib_cache")
    except Exception as e:  # noqa: BLE001
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "arm": "fetch_error", "error": str(e)[:200]}) + "\n")
        continue
    for a in arms:
        kind, th = a.split("_t"); th = int(th)
        r = run_ours(mps, th) if kind == "ours" else run_highs(mps, th)
        r.update({"problem": p, "arm": a, "threads": th, "tl": TL, "commit": COMMIT, "src_dirty": bool(DIRTY), "cpu": CPU})
        with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
        print(p, a, r.get("killed"), (r.get("result") or {}).get("status"), r["wall"], flush=True)
