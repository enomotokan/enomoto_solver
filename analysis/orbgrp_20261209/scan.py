"""ORBGRP の確かめ (HEAD5 の依頼、2026-12-09): 1 問を 1 回解き、対称性のログ (ENOMOTO_MIP_LOG の "MIP: symmetry" と SYM ORBGRP の行) と結果を 1 行の JSON に残す。
python analysis/orbgrp_20261209/scan.py 出力.jsonl 秒 スレッド 種 腕 問題 [問題 ...]
腕: def (既定)、grp (ORBGRP=1)、cx (SYMKEEP=cx)、cxg (SYMKEEP=cx・ORBGRP=1)、grpm (ORBGRP=m)、cxgm (SYMKEEP=cx・ORBGRP=m)。WT (既定は /home/user/es_rel240b) の版で解く。"""
import json, os, subprocess, sys, time
from pathlib import Path
WT = Path(os.environ.get("WT", "/home/user/es_rel240b"))
ARMS = {"def": {}, "grp": {"ENOMOTO_MIP_ORBGRP": "1"}, "cx": {"ENOMOTO_MIP_SYMKEEP": "cx"},
        "cxg": {"ENOMOTO_MIP_SYMKEEP": "cx", "ENOMOTO_MIP_ORBGRP": "1"},
        "grpm": {"ENOMOTO_MIP_ORBGRP": "m"}, "cxgm": {"ENOMOTO_MIP_SYMKEEP": "cx", "ENOMOTO_MIP_ORBGRP": "m"}}
out, tl, th, seed, arm = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
commit = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
for p in sys.argv[6:]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ARMS[arm]); env.update({"ENOMOTO_MIP_THREADS": th, "ENOMOTO_T_MIP_SEED": seed, "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_SYM_DEBUG": "1"})
    t0 = time.time()
    r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                        "--time-limit", tl, "--threads", th], cwd=WT, env=env, capture_output=True, text=True)
    try: res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash", "rc": r.returncode, "err": r.stderr[-300:]}
    sl = [l for l in r.stderr.splitlines() if "full orbitopes" in l or "ORBGRP" in l or "orbital fixing with" in l
          or ("MIP: symmetry:" in l and "generators," in l)][:12]
    row = {"p": p, "arm": arm, "tl": tl, "th": th, "seed": seed, "commit": commit, "status": res.get("status"), "time": round(res.get("time") or 0, 2),
           "nodes": res.get("nodes"), "obj": res.get("objective"), "bound": res.get("bound"), "sym": sl, "wall": round(time.time() - t0, 1)}
    if res.get("status") == "crash": row.update(rc=res["rc"], err=res["err"])
    print(json.dumps({k: row[k] for k in ("p", "arm", "status", "time", "nodes")}, ensure_ascii=False), flush=True)
    with open(out, "a") as f: f.write(json.dumps(row, ensure_ascii=False) + "\n")
