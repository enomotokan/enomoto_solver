"""ROWSYMH 段 1 (数え) の計測: python count.py 出力.jsonl 秒 腕 問題 [...]
1T・種 1 で 1 回ずつ解き、`ENOMOTO_MIP_ROWSYMH=d` の行 (元の問題・前処理の後の G と G_row の形、推論の段の閉包の数、最初の暫定解の改善の幅)、
前処理の縮み (`MIP: presolve: rows ...` の行)、SYMKEEP の行、根の下界・状態・時間を 1 行の JSON に残す。
腕: def (既定)、cx (SYMKEEP=cx)、rt (SYMKEEP=rt: 守る元の群を G_row にし、支配の固定を G_row の動かす列に当てない)、
defc・cxc (def・cx に診断 c: 目的で崩れる行の対称性の不等式の数えと根の下界の伸び)。
WT (既定 /home/user/es_rel240b) の版で解く。同時に 1 つ。同じ (問題, 腕, 秒) の行は飛ばす。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
WT = Path(os.environ.get("WT", "/home/user/es_rel240b"))
ARMS = {"def": {}, "cx": {"ENOMOTO_MIP_SYMKEEP": "cx"}, "rt": {"ENOMOTO_MIP_SYMKEEP": "rt"},
        # 診断 c: 目的で崩れる行の対称性の不等式を根のカットのループの後に足して下界の伸びを見る (根の LP に行を足すので道筋が変わる)
        "defc": {"ENOMOTO_MIP_ROWSYMH": "dc"}, "cxc": {"ENOMOTO_MIP_SYMKEEP": "cx", "ENOMOTO_MIP_ROWSYMH": "dc"}}
out, tl, arm = sys.argv[1], sys.argv[2], sys.argv[3]
done = set()
if Path(out).exists():
    for l in open(out):
        r = json.loads(l)
        done.add((r["p"], r["arm"], r["tl"]))
commit = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
KEEP = re.compile(r"ROWSYMH|SYMKEEP|MIP: presolve: rows|MIP: symmetry: [0-9]+ generators")
for p in sys.argv[4:]:
    if (p, arm, tl) in done:
        continue
    mps = WT / ".miplib_cache" / f"{p}.mps"
    if not mps.exists():
        print(p, "missing", flush=True)
        continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_ROWSYMH": "d"}); env.update(ARMS[arm]); env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_LOG": "1"})
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", "1"],
                           cwd=WT, env=env, capture_output=True, text=True, timeout=float(tl) + 600)
        so, se, rc = r.stdout, r.stderr, r.returncode
    except subprocess.TimeoutExpired as e:
        so, se, rc = "", (e.stderr or b"").decode(errors="replace") if isinstance(e.stderr, bytes) else (e.stderr or ""), -9
    try: res = json.loads([l for l in so.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash", "rc": rc, "err": se[-300:]}
    keep = [l for l in se.splitlines() if KEEP.search(l)]
    row = {"p": p, "arm": arm, "tl": tl, "commit": commit, "status": res.get("status"), "time": round(res.get("time") or 0, 3), "nodes": res.get("nodes"),
           "obj": res.get("objective"), "bound": res.get("bound"), "root_bound": res.get("root_bound"), "first_obj": res.get("first_solution_objective"),
           "keep": keep, "wall": round(time.time() - t0, 1)}
    if row["status"] == "crash":
        row["err"] = res.get("err")
    print(p, arm, row["status"], row["time"], flush=True)
    with open(out, "a") as f: f.write(json.dumps(row, ensure_ascii=False) + "\n")
