"""240 問の候補から、300 秒の既定で根のカットが時間の上限 (time_cap) で止まる問題を探す。
python3 screen.py <出力.jsonl> [ほしい数]。候補 = rel240f の def_t1 (種 1・600 秒) が時間切れ・根の LP 240 秒未満・ノード 20000 未満で、36 問と P58 に入っていない 60 問。
random.Random(20261224) の順に 1 問ずつ、最初の CUTSTOP の行が出たら自分の子を止めて次へ。"""
import json, os, random, signal, subprocess, sys, time, urllib.request, gzip
from pathlib import Path
A = Path(__file__).resolve().parents[1]; WT = A.parent; SW = os.environ["SOLVER_WT"]; OUT = Path(sys.argv[1]); N = int(sys.argv[2]) if len(sys.argv) > 2 else 10
P58 = set(json.loads((A / "lcggain_20261208/p58.json").read_text())); M36 = {j[1] for j in json.loads((A / "boundgap_20261224/jobs_m.json").read_text())}
R = {}
for k in range(4):
    for l in open(A / f"rel240f_20261223/res_s{k}.jsonl"):
        r = json.loads(l)
        if r["cfg"] == "def_t1": R[r["problem"]] = r["result"]
C = sorted(p for p, x in R.items() if x.get("status") == "time_limit" and p not in M36 | P58 and (x.get("root_lp_time") or 1e9) < 240 and (x.get("nodes") or 0) < 20000)
random.Random(20261224).shuffle(C); got = [json.loads(l) for l in OUT.read_text().splitlines()] if OUT.exists() else []; hit = sum(r["reason"] == "time_cap" for r in got)
for p in C:
    if hit >= N: break
    if any(r["p"] == p for r in got): continue
    f = WT / ".miplib_cache" / f"{p}.mps"
    if not f.exists():
        b = urllib.request.urlopen(f"https://miplib.zib.de/WebData/instances/{p}.mps.gz", timeout=300).read(); f.write_bytes(gzip.decompress(b))
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=SW + "/python", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_CUTSTOP_LOG="1", ENOMOTO_T_MIP_SEED="1")
    t0 = time.time(); c = None
    q = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", "300", "--threads", "1"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, text=True, errors="replace", start_new_session=True)
    for l in q.stdout:
        if l.startswith("CUTSTOP"):
            c = json.loads(l[8:]); break
    if q.poll() is None: os.killpg(q.pid, signal.SIGKILL)
    q.wait(); r = dict(p=p, reason=(c or {}).get("reason", "なし"), t_loop=(c or {}).get("t_loop"), t=(c or {}).get("t"), rounds=(c or {}).get("rounds"), wall=round(time.time() - t0, 1))
    hit += r["reason"] == "time_cap"
    with open(OUT, "a") as o: o.write(json.dumps(r) + "\n")
    print(r, hit, flush=True)
