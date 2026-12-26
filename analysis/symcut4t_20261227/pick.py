"""軌道固定 (orbital fixing) の生成元を使う問題を選ぶ (4T の既定で、対称性の段が終わったら止める。秒は比べない)。python3 pick.py 作業木 並列数 → pick.jsonl。python3 pick.py sum"""
import glob, json, os, re, signal, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; OUT = D / "pick.jsonl"; LOCK = threading.Lock()
ALL = list(dict.fromkeys(json.loads((R / "analysis/lcggain_20261208/p58.json").read_text()) + (R / "analysis/rowsymh_20261210/probs240.txt").read_text().split()))
def one(p):
    f = glob.glob(f"{R}/.miplib_cache/{p}.mps*")[0]; rec = dict(p=p, end="終わりの行なし", of=0, orbitope=0, lex=0)
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"{sys.argv[1]}/python", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="4", ENOMOTO_MIP_LOG="1")
    q = subprocess.Popen([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", "300", "--threads", "4"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
    kill = lambda: q.poll() is None and os.killpg(q.pid, signal.SIGKILL)
    t = threading.Timer(300, kill); t.start()
    for l in q.stdout:
        if m := re.search(r"symmetry: orbital fixing with (\d+) of (\d+)", l): rec["of"] = int(m[1])
        if m := re.search(r"symmetry: (\d+) full orbitopes", l): rec["orbitope"] = int(m[1])
        if "twins as orbitopes" in l or "ORBGRP: " in l and not "ORBGRP: 0 " in l: rec["orbitope"] = max(rec["orbitope"], 1)
        if m := re.search(r"symmetry: (\d+) generators, \d+ orbits on .* (\d+) lex-leader rows", l): rec.update(gens=int(m[1]), lex=int(m[2]))
        if re.search(r"MIP: symmetry: none \(", l): rec["gens"] = 0
        if "cut loop done" in l or re.search(r"MIP: cut round 0:|tree start", l): rec["end"] = "根まで"; break
    kill(); t.cancel(); q.stdout.close(); q.wait()
    with LOCK: open(OUT, "a").write(json.dumps(rec, ensure_ascii=False) + "\n")
if sys.argv[1] == "sum":
    C = [json.loads(l) for l in open(OUT)]; g = [r for r in C if r["of"]]
    print("問題", len(C), "根まで", sum(r["end"] == "根まで" for r in C), "生成元あり", sum(bool(r.get("gens")) for r in C), "軌道固定あり", len(g)); print("軌道固定だけ (オービトープ・lex なし)", " ".join(r["p"] for r in g if not r["orbitope"] and not r["lex"])); print("オービトープか lex も", " ".join(r["p"] for r in g if r["orbitope"] or r["lex"])); sys.exit()
done = {json.loads(l)["p"] for l in open(OUT)} if OUT.exists() else set()
with ThreadPoolExecutor(int(sys.argv[2])) as ex: list(ex.map(one, [p for p in ALL if p not in done]))
