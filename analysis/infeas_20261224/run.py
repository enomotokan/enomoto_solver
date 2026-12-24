"""実行不能の問題の時間の内訳 (README.md): 当方 (1T・種 1、ENOMOTO_MIP_LOG・TKSCAN) と HiGHS (1 スレッド) を順に回す。
    python3 run.py <出力 jsonl> <問題,...> [秒=120] [スレッド=1]
当方はログの時刻 (前処理の終わり・根の LP・根の発見法の後・木の始め・終わり) と、TKSCAN の段ごとの込みの CPU 秒、
HiGHS はログの前処理の結果・ノード数・再スタート・状態・秒を記録する。続きから回る。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
import highspy

OUT, PROBS = Path(sys.argv[1]), sys.argv[2].split(",")
TL = sys.argv[3] if len(sys.argv) > 3 else "120"
TH = sys.argv[4] if len(sys.argv) > 4 else "1"
R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

CACHE = Path("/home/user/es_coll/.miplib_cache") if Path("/home/user/es_coll/.miplib_cache").is_dir() else R / ".miplib_cache"
LOGS = Path(__file__).resolve().parent / "logs"
LOGS.mkdir(exist_ok=True)
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()


def ours(p, mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_TKSCAN="1", PYTHONPATH=str(R / "python"))
    t0 = time.time()
    pr = subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", TL, "--threads", TH],
                        env=env, capture_output=True, text=True, errors="replace", cwd="/")
    err = pr.stderr
    (LOGS / f"{p}_ours_t{TH}.err").write_text(err)
    res = next((json.loads(l) for l in reversed(pr.stdout.splitlines()) if l.startswith("{")), {"status": "crash"})
    g = lambda rx: (lambda m: float(m.group(1)) if m else None)(re.search(rx, err))
    tk = next((json.loads(l[7:]) for l in err.splitlines() if l.startswith("TKSCAN {")), {})
    return {
        "status": res.get("status"), "time": res.get("time"), "nodes": res.get("nodes"), "wall": round(time.time() - t0, 2),
        "pretime": g(r"PRETIME total=([0-9.]+)"),
        "prechain": g(r"PRECHAIN L: 1-thread FJ \+ Local-MIP[^\n]*\(([0-9.]+)s\)\n"),
        "root_lp": g(r"MIP: root LP [-0-9.e+]+ \([0-9]+ iters, ([0-9.]+)s\)"),
        "after_heur": g(r"after root heuristics: incumbent [^\n]*\(([0-9.]+)s\)"),
        "tree_start": g(r"TRSTAT: tree start outer [0-9.]+ solve ([0-9.]+)"),
        "finish": g(r"finish start [A-Za-z]+ \(([0-9.]+)s\)"),
        "heur": {m.group(1): float(m.group(2)) for m in re.finditer(r"root heuristic ([^:]+): none \(([0-9.]+)s\)", err)},
        "tk": {k: v[3] for k, v in tk.items() if not k.startswith("s:") and v[3] >= 0.01},
        "presolve_infeasible": "presolve" in err and bool(re.search(r"infeasible (in|by) (the )?presolve|presolve: infeasible", err, re.I)),
    }


def highs(p, mps):
    log = LOGS / f"{p}_highs_t{TH}.log"
    if log.exists():
        log.unlink()
    h = highspy.Highs()
    h.setOptionValue("threads", int(TH))
    h.setOptionValue("time_limit", float(TL))
    h.setOptionValue("log_to_console", False)
    h.setOptionValue("log_file", str(log))
    h.readModel(str(mps))
    t0 = time.time()
    h.run()
    t = time.time() - t0
    txt = log.read_text(errors="replace")
    st = h.modelStatusToString(h.getModelStatus())
    m = re.search(r"Presolve reductions?: ([^\n]*)", txt)
    nodes = re.search(r"\n\s*Nodes\s+([0-9]+)", txt)
    return {"status": st, "time": round(t, 3), "presolve": m.group(1).strip() if m else ("Infeasible in presolve" if "Presolve: Infeasible" in txt or "presolve proves" in txt.lower() else None),
            "nodes": int(nodes.group(1)) if nodes else None, "restarts": txt.count("restarting"),
            "presolve_infeasible": bool(re.search(r"Presolve\s*:\s*Infeasible|Problem status detected on presolve: Infeasible", txt))}


for p in PROBS:
    if p in done:
        continue
    mps = rb.fetch(p, CACHE)
    rec = {"problem": p, "tl": float(TL), "threads": int(TH), "ours": ours(p, mps), "highs": highs(p, mps)}
    with open(OUT, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    o, h = rec["ours"], rec["highs"]
    print(p, o["status"], o["time"], o["nodes"], "|", h["status"], h["time"], h["nodes"], h["restarts"], flush=True)
