"""オービトープが見つかる問題の数え (1T、対称性の段の行だけ読み、根のカットの始まりか上限の秒で止める。秒は比べない)。
python3 scan.py <作業木> <並列数> <出力.jsonl> [ORBDIR の値] [問題 ...]。問題を書かなければ P58 の ×1・q1・q2 と 240 問"""
import json, os, re, signal, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; WT, NP, OUT, OD = sys.argv[1], int(sys.argv[2]), Path(sys.argv[3]), (sys.argv[4] if len(sys.argv) > 4 else "")
P58 = json.loads((R / "analysis/lcggain_20261208/p58.json").read_text())
ALL = sys.argv[5:] or list(dict.fromkeys([p + q for p in P58 for q in ("", "__q1", "__q2")] + (R / "analysis/rowsymh_20261210/probs240.txt").read_text().split()))
LK = threading.Lock(); TL = int(os.environ.get("SCAN_TL", "60"))
def one(p):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"{WT}/python", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1")
    if OD: env["ENOMOTO_MIP_ORBDIR"] = OD
    q = subprocess.Popen([sys.executable, f"{WT}/scripts/run_miplib_benchmark.py", "--worker-ours", f"{R}/.miplib_cache/{p}.mps", "--time-limit", str(TL), "--threads", "1"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
    kill = lambda: q.poll() is None and os.killpg(q.pid, signal.SIGKILL)
    t = threading.Timer(TL + 30, kill); t.start(); rec = dict(p=p, od=OD, end="?", lines=[])
    for l in q.stdout:
        if re.search(r"ORBGRP: [1-9]|ORBPP|ORBDIR|full orbitopes|twins as orbitopes|PPLEX: [1-9]", l): rec["lines"].append(l.strip()[:600])
        if re.search(r"symmetry: (none|\d+ generators)", l): rec["end"] = "対称性の段まで"; rec["lines"].append(l.strip()[:200])
        if re.search(r"MIP: cut round 0:|cut loop done|tree start", l): rec["end"] = "根まで"; break
        if l.startswith("{"): rec["end"] = "終わり"
    kill(); t.cancel(); q.stdout.close(); q.wait()
    with LK: open(OUT, "a").write(json.dumps(rec, ensure_ascii=False) + "\n")
done = {json.loads(l)["p"] for l in open(OUT)} if OUT.exists() else set()
with ThreadPoolExecutor(NP) as ex: list(ex.map(one, [p for p in ALL if p not in done]))
