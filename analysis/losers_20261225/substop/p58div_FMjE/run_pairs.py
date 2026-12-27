"""(../p58_FMjE/run_pairs.py の写し) (analysis/acfix_20261226/run_pairs.py の写し) 組 (問題・種・スレッド数) ごとに 2 腕を続けて直列に走らせる。先に回す腕は組ごとに入れ替える。
python3 run_pairs.py 組.json res.jsonl 作業木 [入れ替えの秒]
組.json = {"tl": 秒, "pairs": [[問題, 種, スレッド数], ...], "arms": [[札, {環境変数}], ...]}。札には _t1・_t4 を付ける。
次の組が 6900 秒に収まらないときは入らずに終わる (同じ命令で続きから)。"""
import json, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent; C = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2]).resolve(); T0 = float(__import__("os").environ.get("PAIRS_T0", time.time())); tl = C["tl"]
def done(): return {(r["tag"], r["problem"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
for i, (p, s, th) in enumerate(C["pairs"]):
    A = C["arms"] if i % 2 == 0 else C["arms"][::-1]; dn = done()
    J = [[p, "ours", s, tl, f"{t}_t{th}", {**e, "THREADS": th}] for t, e in A if (f"{t}_t{th}", p, s) not in dn]
    if not J: continue
    if time.time() - T0 + len(J) * (tl + 40) > 6850: print("続きあり:", p, s, th, flush=True); break
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        json.dump(J, f); f.flush(); subprocess.run([sys.executable, str(D / "run_ab.py"), f.name, str(OUT), sys.argv[3]], check=True)
else: print("全部済み", flush=True)
