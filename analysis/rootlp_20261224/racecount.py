"""4T の根の LP の同時実行で、どの走者の答えを採ったかが回ごとに替わる問題を数える。
python3 racecount.py <作業木> <結果.jsonl> [回数 8]: P58 を 4T・種 1・既定で、根の LP の行 (root LP work) が出るまで回して止める (直列、1 回 100 秒まで)。"""
import json, os, re, subprocess, sys, threading, time
from pathlib import Path
M = Path(__file__).resolve().parents[2]; WT, OUT = sys.argv[1], sys.argv[2]; N = int(sys.argv[3]) if len(sys.argv) > 3 else 8
P = sorted({a[0] for a in json.load(open(M / "analysis/tickscan_20261224/jobs_fill300_t4.json"))})
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(ENOMOTO_DEBUG_RACE="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="4", OPENBLAS_NUM_THREADS="1", PYTHONPATH=WT + "/python")
for k in range(N):
    for p in P:
        pr = subprocess.Popen([sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", str(M / f".miplib_cache/{p}.mps"), "--time-limit", "300", "--threads", "4"],
                              env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, cwd="/")
        t = threading.Timer(100, pr.kill); t.start(); on = False; L = []; it = None
        for l in pr.stderr:
            if "solving the root LP" in l: on = True
            if on and "root race" in l: L.append(l.split("root race: ")[1].strip())
            if on and (m := re.search(r"root LP work: ([\d.]+) tick-s \((\d+) iters, ([\d.]+)s", l)): it = (float(m[1]), int(m[2]), float(m[3])); break
        t.cancel(); pr.kill(); pr.wait(); pr.stderr.close()
        w = "内点法" if any("won true" in x for x in L) else "尺度つき" if any("scaled copy won" in x for x in L) else "尺度なし" if L else "同時実行なし"
        open(OUT, "a").write(json.dumps({"problem": p, "k": k, "win": w if it else "根の LP まで届かず", "lp": it, "race": L}, ensure_ascii=False) + "\n")
